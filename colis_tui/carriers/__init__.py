from __future__ import annotations

from datetime import datetime

from ..detect import detect_carrier
from ..http import HttpClient
from ..models import Parcel, TrackingResult
from .base import Carrier
from .dpd import DpdCarrier
from .laposte import LaPosteCarrier
from .mondial import MondialRelayCarrier
from .vinted import VintedGoCarrier

CARRIER_NAMES = ("auto", "colissimo", "chronopost", "mondial_relay", "vinted_go", "dpd")


class AutoCarrier:
    name = "auto"

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult:
        detected = detect_carrier(parcel.number)
        if detected is None:
            result = TrackingResult(carrier="auto", number=parcel.number, fetched_at=datetime.now())
            result.error = (
                f"transporteur non détecté pour {parcel.number!r} — "
                "précise le champ `carrier` dans la config"
            )
            return result
        return get_carrier(detected).track(parcel, http)


_REGISTRY: dict[str, Carrier] = {
    "auto": AutoCarrier(),
    "colissimo": LaPosteCarrier("colissimo"),
    "chronopost": LaPosteCarrier("chronopost"),
    "mondial_relay": MondialRelayCarrier(),
    "vinted_go": VintedGoCarrier(),
    "dpd": DpdCarrier(),
}


def get_carrier(name: str) -> Carrier:
    key = (name or "auto").strip().lower()
    if key not in _REGISTRY:
        raise KeyError(f"transporteur inconnu: {name!r} (attendu: {', '.join(CARRIER_NAMES)})")
    return _REGISTRY[key]


def track_parcel(parcel: Parcel, http: HttpClient) -> TrackingResult:
    return get_carrier(parcel.carrier).track(parcel, http)
