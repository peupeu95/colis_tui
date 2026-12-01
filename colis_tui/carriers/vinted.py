from __future__ import annotations

from datetime import datetime

from ..detect import clean_number, detect_carrier
from ..http import HttpClient
from ..models import Parcel, TrackingResult

TRACK_PAGE = "https://vintedgo.com/fr/tracking?country=fr&region=europe"


class VintedGoCarrier:
    name = "vinted_go"

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        number = clean_number(parcel.number)
        detected = detect_carrier(number)
        result = TrackingResult(carrier="vinted_go", number=number, url=TRACK_PAGE, fetched_at=datetime.now())
        if detected is None:
            result.error = (
                "numéro non reconnu : colle le n° du transporteur indiqué dans la conversation Vinted "
                "(Colissimo, Chronopost, Mondial Relay...)"
            )
            return result
        from . import get_carrier

        delegate = get_carrier(detected)
        sub = Parcel(number=number, carrier=detected, label=parcel.label, cp=parcel.cp)
        inner = delegate.track(sub, http)
        inner.carrier = f"vinted_go → {inner.carrier}"
        inner.url = inner.url or TRACK_PAGE
        return inner
