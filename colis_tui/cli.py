from __future__ import annotations

import argparse
import sys
from datetime import datetime

from . import __version__
from .carriers import CARRIER_NAMES, track_parcel
from .config import append_parcel, default_config_path, find_config_path, load_config_or_default, remove_parcel
from .demo import demo_config, demo_results
from .http import HttpClient, HttpError
from .models import Parcel
from .notify import NtfyNotifier
from .report import format_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="colis-tui",
        description="Suivi de colis en TUI : Colissimo, Chronopost, Mondial Relay, Vinted Go.",
    )
    parser.add_argument("--version", action="version", version=f"colis-tui {__version__}")
    parser.add_argument("--config", help="chemin du fichier de config (TOML ou JSON)")
    parser.add_argument("--demo", action="store_true", help="mode démo hors-ligne avec données d'exemple")
    parser.add_argument("--timeout", type=float, default=None, help="timeout HTTP en secondes")
    parser.add_argument("--once", action="store_true", help="affiche le rapport de tous les colis puis quitte (pas de TUI)")
    parser.add_argument("--all", action="store_true", help="avec --once : affiche tout l'historique, pas seulement les dernières étapes")
    parser.add_argument("--last", type=int, default=None, help="nombre de dernières étapes à mettre en avant (défaut: 3)")
    parser.add_argument("--refresh", type=int, default=None, help="rafraîchissement auto en secondes (TUI)")
    parser.add_argument("--no-notify", action="store_true", help="désactive les notifications ntfy pour cette exécution")

    sub = parser.add_subparsers(dest="command")

    add = sub.add_parser("add", help="ajoute un colis au fichier de config")
    add.add_argument("--number", required=True, help="numéro de suivi")
    add.add_argument("--carrier", default="auto", choices=CARRIER_NAMES, help="transporteur (défaut: auto)")
    add.add_argument("--label", default="", help="libellé libre (ex: « Vinted — robe »)")
    add.add_argument("--cp", default=None, help="code postal destinataire (requis pour Mondial Relay)")

    sub.add_parser("list", help="liste les colis de la config")

    track = sub.add_parser("track", help="suivi ponctuel d'un numéro, sans config")
    track.add_argument("number", help="numéro de suivi")
    track.add_argument("--carrier", default="auto", choices=CARRIER_NAMES)
    track.add_argument("--label", default="")
    track.add_argument("--cp", default=None, help="code postal destinataire (Mondial Relay)")

    rm = sub.add_parser("rm", help="retire un colis de la config (par index, voir `list`)")
    rm.add_argument("index", type=int)

    sub.add_parser("notify-test", help="envoie une notification ntfy de test (vérifie la config)")
    return parser


def _effective_last(args, settings_last: int) -> int:
    if args.last is not None:
        return max(1, args.last)
    return max(1, settings_last)


def _print_reports(parcels, results, last: int, show_all: bool) -> int:
    ok = 0
    for i, parcel in enumerate(parcels):
        result = results.get(i)
        if result is None:
            print(f"📦 {parcel.display_label}   [{parcel.carrier}]  {parcel.number}")
            print("   … pas encore consulté")
        else:
            print(format_report(parcel, result, last=last, show_all=show_all))
        if result is not None and result.ok:
            ok += 1
        print()
    return 0 if ok > 0 or not parcels else 1


def _make_notifier(cfg, args, http: HttpClient) -> NtfyNotifier | None:
    if args.demo or getattr(args, "no_notify", False):
        return None
    if not cfg.notifications.enabled or not cfg.notifications.topic_url():
        return None
    return NtfyNotifier(cfg.notifications, cfg, http=http)


def cmd_once(args) -> int:
    if args.demo:
        cfg = demo_config()
        results = demo_results()
    else:
        cfg = load_config_or_default(args.config)
        timeout = args.timeout if args.timeout is not None else cfg.settings.timeout
        http = HttpClient(timeout=timeout)
        notifier = _make_notifier(cfg, args, http)
        results = {}
        for i, parcel in enumerate(cfg.parcels):
            results[i] = track_parcel(parcel, http)
            if notifier is not None:
                notifier.check_and_notify(parcel, results[i])
    last = _effective_last(args, cfg.settings.last_events)
    return _print_reports(cfg.parcels, results, last, args.all)


def cmd_track(args) -> int:
    parcel = Parcel(number=args.number, carrier=args.carrier, label=args.label, cp=args.cp)
    if args.demo:
        results = demo_results()
        result = next(iter(results.values()))
        result = type(result)(**{**result.__dict__, "number": parcel.number})
    else:
        timeout = args.timeout or 15.0
        http = HttpClient(timeout=timeout)
        result = track_parcel(parcel, http)
        notifier = _make_notifier(load_config_or_default(args.config), args, http)
        if notifier is not None:
            notifier.check_and_notify(parcel, result)
    last = args.last or 3
    print(format_report(parcel, result, last=last, show_all=args.all))
    return 0 if result.ok else 1


def cmd_add(args) -> int:
    path = find_config_path(args.config) or default_config_path()
    parcel = Parcel(number=args.number, carrier=args.carrier, label=args.label, cp=args.cp)
    append_parcel(path, parcel)
    print(f"✅ colis ajouté à {path}")
    print(f"   label={parcel.label or '-'} carrier={parcel.carrier} number={parcel.number}" + (f" cp={parcel.cp}" if parcel.cp else ""))
    return 0


def cmd_list(args) -> int:
    cfg = load_config_or_default(args.config)
    if cfg.path:
        print(f"config : {cfg.path}")
    if not cfg.parcels:
        print("aucun colis — ajoute-en un avec : colis-tui add --number XXX [--carrier auto] [--label ...]")
        return 0
    for i, p in enumerate(cfg.parcels):
        extra = f"  cp={p.cp}" if p.cp else ""
        print(f"[{i}] {p.display_label}  ({p.carrier})  {p.number}{extra}")
    return 0


def cmd_notify_test(args) -> int:
    cfg = load_config_or_default(args.config)
    print(f"fichier de config lu : {cfg.path or 'aucun (config par défaut en mémoire)'}")
    if not cfg.notifications.enabled:
        print("❌ notifications désactivées : section [notifications] absente ou enabled = false")
        return 1
    url = cfg.notifications.topic_url()
    if not url:
        print("❌ url ou topic vide dans [notifications]")
        return 1
    print(f"POST vers : {url}")
    http = HttpClient(timeout=cfg.settings.timeout)
    headers = {
        "Title": "colis-tui: test de notification",
        "Tags": "package",
        "Priority": cfg.notifications.priority,
    }
    if cfg.notifications.token:
        headers["Authorization"] = f"Bearer {cfg.notifications.token}"
    try:
        http.post_text(url, "test colis-tui — si tu vois ce message, la config ntfy fonctionne", headers=headers)
    except HttpError as exc:
        print(f"❌ ERREUR HTTP : {exc}")
        return 1
    print("✅ notification envoyée — vérifie sur le topic ntfy (web ou app)")
    return 0


def cmd_rm(args) -> int:
    path = find_config_path(args.config)
    if path is None:
        print("aucun fichier de config trouvé", file=sys.stderr)
        return 1
    cfg = load_config_or_default(args.config)
    if not (0 <= args.index < len(cfg.parcels)):
        print(f"index hors limites (0..{len(cfg.parcels) - 1})", file=sys.stderr)
        return 1
    parcel = cfg.parcels[args.index]
    if remove_parcel(path, args.index):
        print(f"🗑 colis supprimé : {parcel.display_label} ({parcel.number})")
        return 0
    print("échec de la suppression", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "add":
        return cmd_add(args)
    if args.command == "list":
        return cmd_list(args)
    if args.command == "rm":
        return cmd_rm(args)
    if args.command == "track":
        return cmd_track(args)
    if args.command == "notify-test":
        return cmd_notify_test(args)
    if args.once:
        return cmd_once(args)
    from .tui import run_tui

    cfg = demo_config() if args.demo else load_config_or_default(args.config)
    if args.refresh is not None:
        cfg.settings.refresh_seconds = args.refresh
    if args.last is not None:
        cfg.settings.last_events = args.last
    if args.timeout is not None:
        cfg.settings.timeout = args.timeout
    return run_tui(cfg, demo=args.demo)


if __name__ == "__main__":
    raise SystemExit(main())
