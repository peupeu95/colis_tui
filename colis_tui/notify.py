from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from .config import default_config_path
from .http import HttpClient, HttpError
from .models import Config, Notifications, Parcel, TrackingResult
from .report import fmt_when

log = logging.getLogger("colis_tui.notify")

MAX_SEEN = 200
MAX_PER_CHECK = 5


def event_hash(ev) -> str:
    raw = f"{ev.when}|{ev.label}|{ev.place or ''}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def state_path_for(cfg: Config) -> Path:
    if cfg.path:
        return Path(cfg.path).parent / "state.json"
    return default_config_path().parent / "state.json"


class NtfyNotifier:
    def __init__(self, notif: Notifications, cfg: Config, http: HttpClient | None = None, state_path: Path | None = None):
        self.notif = notif
        self.cfg = cfg
        self.http = http or HttpClient(timeout=cfg.settings.timeout)
        self.state_path = state_path or state_path_for(cfg)
        self.state: dict[str, list[str]] = self._load()

    def _load(self) -> dict[str, list[str]]:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): [str(h) for h in v] for k, v in data.items() if isinstance(v, list)}
        except (OSError, ValueError):
            pass
        return {}

    def _save(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            log.warning("state non sauvegardé: %s", exc)

    @property
    def active(self) -> bool:
        return self.notif.enabled and bool(self.notif.topic_url())

    def check_and_notify(self, parcel: Parcel, result: TrackingResult) -> list[str]:
        if not self.active or result.error or not result.events:
            return []
        url = self.notif.topic_url()
        key = f"{result.carrier}|{result.number}"
        seen = self.state.get(key)
        if seen is None:
            self.state[key] = [event_hash(e) for e in result.events]
            self._save()
            if not self.notif.notify_on_first_run:
                return []
            seen = []
        seen_set = set(seen)
        new_events = [e for e in result.events if event_hash(e) not in seen_set]
        sent: list[str] = []
        for ev in new_events[:MAX_PER_CHECK]:
            body = f"📦 {fmt_when(ev)}  {ev.label}"
            if ev.place:
                body += f" — {ev.place}"
            body += f"\n({len(result.events)} étape(s) au total — {result.status or ''})"
            headers = {
                "Title": f"colis-tui: {parcel.display_label} [{result.carrier}]",
                "Tags": "package",
                "Priority": self.notif.priority,
            }
            if result.url:
                headers["Click"] = result.url
            if self.notif.token:
                headers["Authorization"] = f"Bearer {self.notif.token}"
            try:
                self.http.post_text(url, body, headers=headers)
            except HttpError as exc:
                log.warning("notification ntfy échouée pour %s: %s", key, exc)
                break
            sent.append(body)
            seen_set.add(event_hash(ev))
        if sent:
            self.state[key] = list(seen_set)[-MAX_SEEN:]
            self._save()
        elif new_events:
            self.state[key] = [event_hash(e) for e in result.events][-MAX_SEEN:]
            self._save()
        return sent
