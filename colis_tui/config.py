from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

from .models import Config, Notifications, Parcel, Settings

ENV_VAR = "COLIS_TUI_CONFIG"
DEFAULT_REL = Path(".config/colis-tui/config.toml")
CANDIDATE_NAMES = ("colis-tui.toml", "colis-tui.json", "config.toml", "config.json")


def default_config_path() -> Path:
    return Path.home() / DEFAULT_REL


def find_config_path(explicit: str | None = None) -> Path | None:
    if explicit:
        return Path(explicit)
    env = os.environ.get(ENV_VAR)
    if env:
        return Path(env)
    cwd = Path.cwd()
    for name in CANDIDATE_NAMES:
        if (cwd / name).is_file():
            return cwd / name
    default = default_config_path()
    if default.is_file():
        return default
    return None


def _parcel_from_dict(data: dict) -> Parcel:
    return Parcel(
        number=str(data.get("number", "")).strip(),
        carrier=str(data.get("carrier", "auto")).strip().lower() or "auto",
        label=str(data.get("label", "")).strip(),
        cp=(str(data["cp"]).strip() if data.get("cp") else None),
    )


def load_config(path: Path) -> Config:
    cfg = Config(path=str(path))
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
    else:
        data = tomllib.loads(text)
    settings = data.get("settings", {})
    cfg.settings = Settings(
        refresh_seconds=int(settings.get("refresh_seconds", 300)),
        last_events=int(settings.get("last_events", 3)),
        timeout=float(settings.get("timeout", 15.0)),
    )
    notif = data.get("notifications", {})
    cfg.notifications = Notifications(
        enabled=bool(notif.get("enabled", False)),
        url=str(notif.get("url", "")).strip(),
        topic=str(notif.get("topic", "")).strip(),
        token=(str(notif["token"]).strip() if notif.get("token") else None),
        priority=str(notif.get("priority", "default")),
        notify_on_first_run=bool(notif.get("notify_on_first_run", False)),
    )
    for raw in data.get("parcels", []):
        parcel = _parcel_from_dict(raw)
        if parcel.number:
            cfg.parcels.append(parcel)
    return cfg


def load_config_or_default(explicit: str | None = None) -> Config:
    path = find_config_path(explicit)
    if path is None or not path.is_file():
        return Config(path=str(path) if path else None)
    return load_config(path)


def _toml_value(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def append_parcel(path: Path, parcel: Parcel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".json":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = {"settings": {"refresh_seconds": 300, "last_events": 3}, "parcels": []}
        data.setdefault("parcels", []).append(
            {
                "label": parcel.label,
                "carrier": parcel.carrier,
                "number": parcel.number,
                **({"cp": parcel.cp} if parcel.cp else {}),
            }
        )
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return
    lines = ["", "[[parcels]]"]
    if parcel.label:
        lines.append(f"label = {_toml_value(parcel.label)}")
    lines.append(f"carrier = {_toml_value(parcel.carrier or 'auto')}")
    lines.append(f"number = {_toml_value(parcel.number)}")
    if parcel.cp:
        lines.append(f"cp = {_toml_value(parcel.cp)}")
    lines.append("")
    header = ""
    if not path.exists():
        header = '[settings]\nrefresh_seconds = 300\nlast_events = 3\n\n'
    with path.open("a", encoding="utf-8") as fh:
        fh.write(header + "\n".join(lines))


def remove_parcel(path: Path, index: int) -> bool:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        parcels = data.get("parcels", [])
        if not (0 <= index < len(parcels)):
            return False
        parcels.pop(index)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return True
    text = path.read_text(encoding="utf-8")
    blocks = re_split_parcel_blocks(text)
    if not (0 <= index < len(blocks)):
        return False
    kept = [b for i, b in enumerate(blocks) if i != index]
    head = text.split("[[parcels]]")[0]
    path.write_text(head + "".join(kept), encoding="utf-8")
    return True


def re_split_parcel_blocks(text: str) -> list[str]:
    import re

    parts = re.split(r"(?=^\[\[parcels\]\])", text, flags=re.M)
    blocks = [p for p in parts if p.strip().startswith("[[parcels]]")]
    return blocks
