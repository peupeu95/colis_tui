from __future__ import annotations

import json
import re
from datetime import datetime

from ..detect import clean_number
from ..htmltools import hidden_field, strip_tags, table_rows
from ..http import HttpClient, HttpError
from ..models import Event, Parcel, TrackingResult

PAGE_URL = "https://www.mondialrelay.com/en-gb/parcel-tracking/?language=EN"
SEARCH_URL = "https://www.mondialrelay.com/_mvc/fr-FR/SuiviExpedition/RechercherJsonResponsive"
LEGACY_URL = "https://www.mondialrelay.com/ww2/public/mr_suivi.aspx"
USER_PAGE = "https://www.mondialrelay.com/en-gb/parcel-tracking/?ens=MRUPELAM74&exp={number}&language=FR"

DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
TIME_RE = re.compile(r"\b(\d{1,2}:\d{2})\b")

NOT_FOUND_MARKERS = (
    "expédition est inconnue",
    "epedition est inconnue",
    "service est indisponible",
    "veuillez renseigner les informations",
    "numéro de colis invalide",
    "renseignez un code postal",
    "erreur de saisie",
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
        url=USER_PAGE.format(number=number),
        fetched_at=datetime.now(),
    )
    low = page.lower()
    for marker in NOT_FOUND_MARKERS:
        if marker in low:
            if "renseigner" in marker or "code postal" in marker:
                result.error = "Mondial Relay exige le code postal du destinataire (champ `cp` dans la config)"
            else:
                result.error = "numéro inconnu de Mondial Relay (ou code postal incorrect)"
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
    result.delivered = any(k in result.status.lower() for k in ("livré", "livre", "remis", "distribué"))
    return result


def parse_mr_json(body: str, number: str) -> TrackingResult:
    result = TrackingResult(
        carrier="mondial_relay",
        number=number,
        url=USER_PAGE.format(number=number),
        fetched_at=datetime.now(),
    )
    try:
        payload = json.loads(body)
    except ValueError:
        result.error = "réponse non JSON de Mondial Relay"
        return result
    if not payload.get("Success"):
        details = []
        for entry in payload.get("ModelState") or []:
            if isinstance(entry, dict) and entry.get("Item2"):
                text = strip_tags(str(entry["Item2"]))
                if text:
                    details.append(text)
        msg = " ".join(details) or (strip_tags(payload.get("Message") or "") or "recherche infructueuse")
        result.error = f"Mondial Relay : {msg} (numéro inconnu ou code postal incorrect)"
        return result
    message = payload.get("Message") or ""
    events: list[Event] = []
    step_re = re.compile(
        r'<p class="center">\s*(\d{1,2}:\d{2})\s*</p>\s*</div>\s*<div class="col-xs-8[^"]*">\s*<p>(.*?)</p>',
        re.S,
    )
    for part in re.split(r'class="bloc[^"]*infos-colis suivre[^"]*"', message)[1:]:
        dm = re.search(r"<p>\s*(\d{2}/\d{2}/\d{4})\s*</p>", part)
        if not dm:
            continue
        day, month, year = (int(x) for x in dm.group(1).split("/"))
        for time_text, label_html in step_re.findall(part):
            label = strip_tags(label_html)
            if not label:
                continue
            h, m = time_text.split(":")
            events.append(Event(when=datetime(year, month, day, int(h), int(m)), label=label))
    events.sort(key=lambda e: e.when or datetime.min)
    seen: set[tuple] = set()
    deduped: list[Event] = []
    for ev in events:
        key = (ev.when, ev.label)
        if key not in seen:
            seen.add(key)
            deduped.append(ev)
    result.events = deduped
    if not events:
        result.error = "aucun événement de suivi trouvé (réponse Mondial Relay vide)"
        return result
    result.status = events[-1].label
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
                carrier=self.name, number=number, url=USER_PAGE.format(number=number), fetched_at=datetime.now()
            )
            result.error = "code postal destinataire requis (champ `cp` dans la config, ex. cp = \"95400\")"
            return result
        try:
            page = http.get(PAGE_URL, headers={"Accept": "text/html,application/xhtml+xml,*/*"})
            token = hidden_field(page, "__RequestVerificationToken")
            fields = {
                "__RequestVerificationToken": token,
                "IdChampDeRetour": "suivie_mon_colis",
                "CodeMarque": "",
                "NumeroExpedition": number,
                "CodePostal": cp,
                "AfficherPrix": "False",
                "EstSelectionnable": "True",
                "estRechercheImpression": "true",
                "villeCodePostal": "",
                "mapCodePostal": "",
            }
            body = http.post_form(
                SEARCH_URL,
                fields,
                headers={
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": PAGE_URL,
                },
            )
        except HttpError as exc:
            result = TrackingResult(carrier=self.name, number=number, url=USER_PAGE.format(number=number), fetched_at=datetime.now())
            result.error = str(exc)
            return result
        result = parse_mr_json(body, number)
        if result.ok and result.events:
            return result
        legacy_error = result.error
        try:
            legacy_page = http.get(f"{LEGACY_URL}?cab={number}")
            fields = {
                "__EVENTTARGET": "",
                "__EVENTARGUMENT": "",
                "__VIEWSTATE": hidden_field(legacy_page, "__VIEWSTATE"),
                "__VIEWSTATEGENERATOR": hidden_field(legacy_page, "__VIEWSTATEGENERATOR"),
                "__EVENTVALIDATION": hidden_field(legacy_page, "__EVENTVALIDATION"),
                "ctl00$css_ol": "",
                "ctl00$MasterPlace$Txt_Search_Num_01": number,
                "ctl00$MasterPlace$Txt_Search_CP_01": cp,
                "ctl00$MasterPlace$Btn_Rechercher_01": "Rechercher",
            }
            legacy_result_page = http.post_form(f"{LEGACY_URL}?cab={number}", fields)
        except HttpError:
            return result if result.error else TrackingResult(carrier=self.name, number=number, error=legacy_error, fetched_at=datetime.now())
        legacy = parse_mr_page(legacy_result_page, number)
        if legacy.ok and legacy.events:
            return legacy
        if result.error and "inconnu" not in result.error and "code postal" not in result.error:
            return result
        result.error = result.error or legacy.error or "numéro inconnu de Mondial Relay (ou code postal incorrect)"
        return result
