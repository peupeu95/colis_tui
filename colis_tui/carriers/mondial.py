from __future__ import annotations

import re
from datetime import datetime

from ..detect import clean_number
from ..htmltools import hidden_field, table_rows
from ..http import HttpClient, HttpError
from ..models import Event, Parcel, TrackingResult

BASE_URL = "https://www.mondialrelay.com/ww2/public/mr_suivi.aspx"
PAGE_URL = "https://www.mondialrelay.fr/fr/particulier/suivi-de-colis"

DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\b")

NOT_FOUND_MARKERS = (
    "expédition est inconnue",
    "epedition est inconnue",
    "service est indisponible",
    "veuillez renseigner les informations",
    "numéro de colis invalide",
    "renseignez un code postal",
)


def _parse_when(cells: list[str]) -> tuple[datetime | None, list[str]]:
    when: datetime | None = None
    rest: list[str] = []
    for cell in cells:
        dm = DATE_RE.search(cell)
        tm = TIME_RE.search(cell)
        if dm and when is None:
            try:
                when = datetime.strptime(dm.group(1), "%d/%m/%Y")
                if tm:
                    h, m = tm.group(1).split(":")
                    when = when.replace(hour=int(h), minute=int(m))
                rest.append(DATE_RE.sub("", TIME_RE.sub("", cell)).strip(" ,;"))
            except ValueError:
                rest.append(cell)
        elif tm and when is not None and re.fullmatch(r"\d{1,2}:\d{2}", cell.strip()):
            h, m = tm.group(1).split(":")
            when = when.replace(hour=int(h), minute=int(m))
        else:
            rest.append(cell)
    return when, [c for c in rest if c]


def parse_mr_page(page: str, number: str) -> TrackingResult:
    result = TrackingResult(
        carrier="mondial_relay",
        number=number,
        url=f"{BASE_URL}?cab={number}",
        fetched_at=datetime.now(),
    )
    low = page.lower()
    for marker in NOT_FOUND_MARKERS:
        if marker in low:
            if "renseigner" in marker or "code postal" in marker:
                result.error = "Mondial Relay exige le code postal du destinataire (champ `cp` dans la config)"
            else:
                result.error = "numéro inconnu de Mondial Relay (ou service indisponible)"
            return result
    events: list[Event] = []
    for row in table_rows(page):
        if not row:
            continue
        when, rest = _parse_when(row)
        if when is None:
            continue
        label = rest[0] if rest else ""
        place = " — ".join(rest[1:]) if len(rest) > 1 else None
        events.append(Event(when=when, label=label, place=place))
    events.sort(key=lambda e: e.when or datetime.min)
    seen: set[tuple] = set()
    deduped: list[Event] = []
    for ev in events:
        key = (ev.when, ev.label, ev.place)
        if key not in seen:
            seen.add(key)
            deduped.append(ev)
    result.events = deduped
    if not result.events:
        result.error = "aucun événement trouvé sur la page Mondial Relay"
        return result
    result.status = result.events[-1].label
    result.status_code = None
    result.delivered = any(k in result.status.lower() for k in ("livré", "livre", "remis", "distribué"))
    return result


class MondialRelayCarrier:
    name = "mondial_relay"

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        number = clean_number(parcel.number)
        cp = (parcel.cp or "").strip()
        if not re.fullmatch(r"\d{8}", number):
            result = TrackingResult(carrier=self.name, number=parcel.number, fetched_at=datetime.now())
            result.error = f"numéro Mondial Relay invalide (8 chiffres attendus) : {parcel.number!r}"
            return result
        if not re.fullmatch(r"\d{5}", cp):
            result = TrackingResult(
                carrier=self.name, number=number, url=f"{BASE_URL}?cab={number}", fetched_at=datetime.now()
            )
            result.error = "code postal destinataire requis (champ `cp` dans la config, ex. cp = \"75001\")"
            return result
        try:
            page = http.get(f"{BASE_URL}?cab={number}")
            fields = {
                "__EVENTTARGET": "",
                "__EVENTARGUMENT": "",
                "__VIEWSTATE": hidden_field(page, "__VIEWSTATE"),
                "__VIEWSTATEGENERATOR": hidden_field(page, "__VIEWSTATEGENERATOR"),
                "__EVENTVALIDATION": hidden_field(page, "__EVENTVALIDATION"),
                "ctl00$css_ol": "",
                "ctl00$MasterPlace$Txt_Search_Num_01": number,
                "ctl00$MasterPlace$Txt_Search_CP_01": cp,
                "ctl00$MasterPlace$Btn_Rechercher_01": "Rechercher",
            }
            result_page = http.post_form(f"{BASE_URL}?cab={number}", fields)
        except HttpError as exc:
            result = TrackingResult(carrier=self.name, number=number, url=f"{BASE_URL}?cab={number}", fetched_at=datetime.now())
            result.error = str(exc)
            return result
        return parse_mr_page(result_page, number)
