from __future__ import annotations

import json
import re
from datetime import datetime

from ..detect import clean_number
from ..htmltools import strip_tags
from ..http import HttpClient, HttpError
from ..models import Event, Parcel, TrackingResult
from .laposte import API_URL, USER_AGENT, parse_suivi_unifie

TRACE_URL = "https://trace.dpd.fr/fr/trace/{number}"
MYDPD_URL = "https://my.dpd.fr/{number}"
DPDGROUP_URL = "https://www.dpdgroup.com/fr/mydpd/my-parcels/search?lang=fr&parcelNumber={number}"


def browser_links(number: str) -> str:
    return f"{TRACE_URL.format(number=number)} | {MYDPD_URL.format(number=number)} | {DPDGROUP_URL.format(number=number)}"

ROW_RE = re.compile(r'<tr[^>]*id="[^"]*ligneTableTrace[^"]*"[^>]*>(.*?)</tr>', re.S | re.I)
CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S | re.I)
INFO_PAIRS_RE = re.compile(r'<ul[^>]*class="[^"]*tableInfosAR[^"]*"[^>]*>(.*?)</ul>', re.S | re.I)
LI_RE = re.compile(r"<li[^>]*>(.*?)</li>", re.S | re.I)

NOT_FOUND_MARKERS = ("inconnu", "n'existe pas", "introuvable", "aucun colis", "ne correspond")
CF_MARKERS = ("just a moment", "challenges.cloudflare.com", "attention required")


def _parse_when(date_text: str, hour_text: str) -> datetime | None:
    date_text = (date_text or "").strip()
    hour_text = (hour_text or "").strip()
    if not date_text:
        return None
    text = f"{date_text} {hour_text}".strip()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_trace_page(page: str, number: str) -> TrackingResult:
    result = TrackingResult(
        carrier="dpd",
        number=number,
        url=TRACE_URL.format(number=number),
        fetched_at=datetime.now(),
    )
    low = page.lower()
    if any(m in low for m in CF_MARKERS):
        result.error = (
            "suivi DPD indisponible en direct (Cloudflare bloque les clients non-navigateur) — "
            f"ouvre dans un navigateur : {browser_links(number)}"
        )
        return result
    if any(m in low for m in NOT_FOUND_MARKERS):
        result.error = "numéro de colis inconnu de DPD France (pas encore remis à DPD ?)"
        return result
    events: list[Event] = []
    for row_html in ROW_RE.findall(page):
        cells = [strip_tags(c) for c in CELL_RE.findall(row_html)]
        cells = [c for c in cells if c]
        if len(cells) < 3:
            continue
        when = _parse_when(cells[0], cells[1])
        label = cells[2]
        place = cells[3] if len(cells) >= 4 else None
        events.append(Event(when=when, label=label, place=place))
    events.sort(key=lambda e: e.when or datetime.min)
    result.events = events
    if not events:
        result.error = "aucun événement trouvé sur trace.dpd.fr (structure de page changée ?)"
        return result
    result.status = events[-1].label
    status_low = result.status.lower().replace("livraison", "")
    result.delivered = any(k in status_low for k in ("livr", "remis", "distribu"))
    for info_html in INFO_PAIRS_RE.findall(page):
        items = [strip_tags(x) for x in LI_RE.findall(info_html)]
        items = [x for x in items if x]
        for k, v in zip(items[::2], items[1::2]):
            kl = k.lower()
            if "livraison" in kl and ("prév" in kl or "prev" in kl) and not result.delivered:
                result.estimated_delivery = v
    return result


class DpdCarrier:
    name = "dpd"

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        number = clean_number(parcel.number)
        url = TRACE_URL.format(number=number)
        if not re.fullmatch(r"\d{14}", number):
            result = TrackingResult(carrier=self.name, number=parcel.number, url=url, fetched_at=datetime.now())
            result.error = f"numéro DPD invalide (14 chiffres attendus) : {parcel.number!r}"
            return result
        try:
            body = http.get(
                API_URL.format(code=number),
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            result = parse_suivi_unifie(json.loads(body), number, "dpd")
            if result.ok and result.events:
                result.carrier = "dpd"
                result.url = url
                return result
        except (HttpError, ValueError, KeyError):
            pass
        try:
            body = http.get(url, headers={"Accept": "text/html,application/xhtml+xml,*/*", "Accept-Language": "fr-FR,fr;q=0.9"})
        except HttpError as exc:
            result = TrackingResult(carrier=self.name, number=number, url=url, fetched_at=datetime.now())
            if exc.status == 403:
                result.error = (
                    "suivi DPD indisponible en direct (Cloudflare 403) — ouvre dans un navigateur : "
                    f"{browser_links(number)}"
                )
            else:
                result.error = str(exc)
            return result
        return parse_trace_page(body, number)
