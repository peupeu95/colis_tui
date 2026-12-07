from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Parcel:
    number: str
    carrier: str = "auto"
    label: str = ""
    cp: str | None = None

    @property
    def display_label(self) -> str:
        return self.label or self.number


@dataclass
class Event:
    when: datetime | None
    label: str
    place: str | None = None
    code: str | None = None


@dataclass
class TrackingResult:
    carrier: str
    number: str
    events: list[Event] = field(default_factory=list)
    status: str | None = None
    status_code: str | None = None
    delivered: bool = False
    estimated_delivery: str | None = None
    url: str | None = None
    error: str | None = None
    fetched_at: datetime | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def latest(self) -> Event | None:
        return self.events[-1] if self.events else None


@dataclass
class Settings:
    refresh_seconds: int = 300
    last_events: int = 3
    timeout: float = 15.0


@dataclass
class Notifications:
    enabled: bool = False
    url: str = ""
    topic: str = ""
    token: str | None = None
    priority: str = "default"
    notify_on_first_run: bool = False

    def topic_url(self) -> str | None:
        if not self.url:
            return None
        if self.topic:
            return self.url.rstrip("/") + "/" + self.topic.lstrip("/")
        return self.url


@dataclass
class Config:
    settings: Settings = field(default_factory=Settings)
    notifications: Notifications = field(default_factory=Notifications)
    parcels: list[Parcel] = field(default_factory=list)
    path: str | None = None
