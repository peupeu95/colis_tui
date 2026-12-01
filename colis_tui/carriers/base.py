from __future__ import annotations

from typing import Protocol

from ..http import HttpClient
from ..models import Parcel, TrackingResult


class Carrier(Protocol):
    name: str

    def track(self, parcel: Parcel, http: HttpClient) -> TrackingResult: ...
