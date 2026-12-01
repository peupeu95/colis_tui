from __future__ import annotations

import json
import re
from datetime import datetime

from ..detect import clean_number
from ..http import HttpClient, HttpError
from ..models import Event, Parcel, TrackingResult

PUBLIC_URL = "https://my.dpd.fr/{number}"
APP_URL = "https://www.dpdgroup.com/fr/mydpd/"
API_URL = "https://www.dpdgroup.com/fr/mydpd/api/parcels?parcelType=INCOMING&parcelNumber={number}"

EVENT_KEYS = ("history", "events", "trackingEvents", "statusHistory", "scans", "shipmentHistory", "parcelHistory", "statusList")
DATE_KEYS = ("date", "timestamp", "eventDate", "dateTime", "datetime", "when")
LABEL_KEYS = ("label", "description", "status", "message", "event", "text", "libelle", "displayName")
PLACE_KEYS = ("location", "place", "city", "site", "depot", "center")


def _parse_date_flexible(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000.0 if value > 1e12 else value)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d.%m.%Y %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _find_event_dicts(obj, found: list) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.lower() in EVENT_KEYS and isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        found.append(item)
            else:
                _find_event_dicts(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _find_event_dicts(item, found)


def _find_parcel(obj, number: str):
    if isinstance(obj, dict):
        if str(obj.get("parcelNumber") or obj.get("parcel_number") or "") == number:
            return obj
        for value in obj.values():
            found = _find_parcel(value, number)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _find_parcel(item, number)
            if found is not None:
                return found
    return None


def _first_text(obj: dict, keys: tuple) -> str | None:
    for key in keys:
        for k, v in obj.items():
            if k.lower() == key and v:
                return str(v)
    return None


def parse_dpd_payload(payload, number: str) -> TrackingResult:
    result = TrackingResult(
        carrier="dpd",
        number=number,
        url=PUBLIC_URL.format(number=number),
        fetched_at=datetime.now(),
    )
    if isinstance(payload, dict) and payload.get("viewType") == "NOT_FOUND":
        result.error = "numéro inconnu de DPD (viewType NOT_FOUND)"
        return result
    parcel = _find_parcel(payload, number)
    if parcel is None and isinstance(payload, dict):
        lists = payload.get("parcelList") or {}
        for key in ("incoming", "sending"):
            items = lists.get(key) or []
            if items and isinstance(items[0], dict):
                parcel = items[0]
                break
    if parcel is None:
        result.error = "colis non trouvé dans la réponse DPD"
        return result
    raw_events: list[dict] = []
    _find_event_dicts(parcel, raw_events)
    events: list[Event] = []
    for item in raw_events:
        label = _first_text(item, LABEL_KEYS)
        if not label:
            continue
        when = _parse_date_flexible(_first_text(item, DATE_KEYS))
        place = _first_text(item, PLACE_KEYS)
        events.append(Event(when=when, label=label, place=place))
    events.sort(key=lambda e: e.when or datetime.min)
    seen: set[tuple] = set()
    deduped: list[Event] = []
    for ev in events:
        key = (ev.when, ev.label)
        if key not in seen:
            seen.add(key)
            deduped.append(ev)
    result.events = deduped
    status = _first_text(parcel, ("status", "state", "currentStatus")) or ""
    shipment = parcel.get("shipment") if isinstance(parcel.get("shipment"), dict) else {}
    if not status and isinstance(shipment, dict):
        status = str(shipment.get("status") or shipment.get("state") or "")
    if not status and events:
        status = events[-1].label
    result.status = status or (events[-1].label if events else None) or "Statut inconnu"
    low = result.status.lower()
    result.delivered = any(k in low for k in ("delivered", "livr", "remis", "distribu"))
    if isinstance(shipment, dict) and shipment.get("deliveryDate"):
        est = str(shipment["deliveryDate"])
        if shipment.get("deliveryTimeFrom"):
            est += f" {shipment['deliveryTimeFrom']}"
            if shipment.get("deliveryTimeTo"):
                est += f"-{shipment['deliveryTimeTo']}"
        result.estimated_delivery = None if result.delivered else est
    if not result.events and not result.error:
        result.error = "aucun événement de suivi dans la réponse DPD (le suivi public myDPD peut nécessiter une session navigateur)"
    return result


class DpdCarrier:
    name = "dpd"

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        number = clean_number(parcel.number)
        url = PUBLIC_URL.format(number=number)
        if not re.fullmatch(r"\d{14}", number):
            result = TrackingResult(carrier=self.name, number=parcel.number, url=url, fetched_at=datetime.now())
            result.error = f"numéro DPD invalide (14 chiffres attendus) : {parcel.number!r}"
            return result
        try:
            http.get(url, headers={"Accept": "text/html,application/xhtml+xml,*/*"})
            body = http.get(
                API_URL.format(number=number),
                headers={
                    "Accept": "application/json, text/plain, */*",
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": f"https://www.dpdgroup.com/fr/mydpd/my-parcels/search?parcelNumber={number}",
                },
            )
        except HttpError as exc:
            result = TrackingResult(carrier=self.name, number=number, url=url, fetched_at=datetime.now())
            if exc.status in (401, 403):
                result.error = (
                    "l'API myDPD exige une session (401/403) — le suivi public est sur "
                    f"{url} (ouvre ce lien dans un navigateur)"
                )
            else:
                result.error = str(exc)
            return result
        try:
            payload = json.loads(body)
        except ValueError:
            result = TrackingResult(carrier=self.name, number=number, url=url, fetched_at=datetime.now())
            result.error = "réponse non JSON de myDPD (page de garde ?) — ouvre " + url
            return result
        return parse_dpd_payload(payload, number)
