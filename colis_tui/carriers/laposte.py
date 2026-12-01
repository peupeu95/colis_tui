from __future__ import annotations

import json
from datetime import datetime

from ..http import HttpClient, HttpError
from ..models import Event, Parcel, TrackingResult

API_URL = "https://www.laposte.fr/ssu/sun/back/suivi-unifie/{code}?lang=fr"
PAGE_URL = "https://www.laposte.fr/outils/suivre-vos-envois?code={code}"
USER_AGENT = "PostmanRuntime/7.49.1"

COLISSIMO_STATUS = {
    "EXPANN": "Pris en charge",
    "EDRDEP": "En cours d'acheminement",
    "EDRINT": "En cours d'acheminement",
    "ACHNAT": "En cours d'acheminement",
    "ACHORI": "En cours d'acheminement",
    "ACHERI": "En cours d'acheminement",
    "ACHDOU": "En cours d'acheminement",
    "DISINTAS": "En cours de distribution",
    "DISARR": "En cours de distribution",
    "DISTOU": "En cours de distribution",
    "DISIRST": "En cours de distribution",
    "AARIDOU": "En cours d'acheminement",
    "AARENDDOU": "En cours d'acheminement",
    "AARIREF": "En cours d'acheminement",
    "DISINS": "Disponible en point de retrait",
    "ACHIECA": "Problème d'acheminement",
    "AARAREF": "Problème d'acheminement",
    "AARABECH": "Problème d'acheminement",
    "DISIECHEC": "Échec de distribution",
    "DESLIVD": "Livré",
    "DESOBS": "Livré",
    "DESLIVHD": "Livré (retiré en point de retrait)",
    "DESMDREXP": "Retour à l'expéditeur",
}

CHRONOPOST_STATUS = {
    "PC1": "Pris en charge",
    "ET1": "En cours d'acheminement",
    "EP1": "En cours d'acheminement",
    "MD2": "En cours d'acheminement",
    "DR1": "En cours d'acheminement",
    "MD1": "En livraison",
    "AG1": "Disponible en point de retrait",
    "RE1": "Retour à l'expéditeur",
    "DI1": "Livré",
}

DELIVERED_CODES = {"DESLIVD", "DESOBS", "DESLIVHD", "DI1"}


def _parse_date(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000.0)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_suivi_unifie(payload, number: str, expected: str) -> TrackingResult:
    result = TrackingResult(
        carrier=expected,
        number=number,
        url=PAGE_URL.format(code=number),
        fetched_at=datetime.now(),
    )
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        result.error = "réponse inattendue de La Poste (colis non reconnu ?)"
        return result
    envelope = payload[0]
    if envelope.get("returnCode") != 200:
        result.error = "numéro de suivi non reconnu par La Poste"
        return result
    shipment = envelope.get("shipment")
    if not isinstance(shipment, dict):
        result.error = "réponse inattendue de La Poste (pas de données colis)"
        return result
    product = str(shipment.get("product") or "").lower()
    result.carrier = {"colissimo": "colissimo", "chronopost": "chronopost"}.get(product, result.carrier)
    status_map = COLISSIMO_STATUS if product == "colissimo" else CHRONOPOST_STATUS
    events_raw = [e for e in (shipment.get("event") or []) if isinstance(e, dict)]
    events: list[Event] = []
    for raw in events_raw:
        code = raw.get("group") if product == "colissimo" else raw.get("code")
        label = raw.get("label") or status_map.get(code) or code or ""
        place = raw.get("place") or raw.get("city") or None
        events.append(Event(when=_parse_date(raw.get("date")), label=str(label), place=place, code=code))
    events.sort(key=lambda e: e.when or datetime.min)
    result.events = events
    current = shipment.get("currentState") or {}
    if product == "colissimo":
        code = current.get("code") or (events[-1].code if events else None)
        status_label = current.get("shortLabel") or (events[-1].label if events else None)
    else:
        codes = [e.code for e in events]
        code = "RE1" if "RE1" in codes and "DI1" not in codes else (events[-1].code if events else None)
        status_label = current.get("shortLabel") or (events[-1].label if events else None)
    result.status_code = code
    result.status = status_label or (status_map.get(code) if code else None) or "Statut inconnu"
    result.delivered = bool(code in DELIVERED_CODES) or bool(shipment.get("isFinal"))
    result.estimated_delivery = None if result.delivered else shipment.get("estimDate")
    if not result.events and result.error is None and not result.status:
        result.error = "aucun événement de suivi pour ce numéro"
    return result


class LaPosteCarrier:
    def __init__(self, name: str = "colissimo"):
        self.name = name

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        number = parcel.number.strip()
        url = API_URL.format(code=number)
        try:
            body = http.get(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        except HttpError as exc:
            result = TrackingResult(carrier=self.name, number=number, url=PAGE_URL.format(code=number), fetched_at=datetime.now())
            if exc.status == 403:
                result.error = "accès refusé par laposte.fr (403) — réessaie plus tard"
            elif exc.status == 429:
                result.error = "trop de requêtes vers laposte.fr (429) — patiente un peu"
            else:
                result.error = str(exc)
            return result
        try:
            payload = json.loads(body)
        except ValueError:
            result = TrackingResult(carrier=self.name, number=number, url=PAGE_URL.format(code=number), fetched_at=datetime.now())
            result.error = "réponse non JSON de laposte.fr"
            return result
        return parse_suivi_unifie(payload, number, self.name)
