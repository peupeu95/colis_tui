from __future__ import annotations

import curses
import queue
import threading
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .carriers import CARRIER_NAMES, track_parcel
from .config import append_parcel, default_config_path, load_config, remove_parcel
from .demo import demo_results
from .http import HttpClient
from .models import Config, Parcel, TrackingResult
from .notify import NtfyNotifier
from .report import fmt_when, short_status

ADD_FIELDS = [
    ("libellé (vide = ok)", ""),
    ("transporteur (auto | " + " | ".join(c for c in CARRIER_NAMES if c != "auto") + ")", "auto"),
    ("numéro de suivi", ""),
    ("code postal destinataire (Mondial Relay, vide = ignorer)", ""),
]

HELP = """  ↑/↓ ou j/k : choisir un colis      r : rafraîchir      R : tout rafraîchir
  h : historique complet / dernières étapes seulement
  a : ajouter un colis   d : supprimer le colis sélectionné
  g/G : début/fin de liste           q : quitter"""


class TuiApp:
    def __init__(self, cfg: Config, demo: bool = False):
        self.cfg = cfg
        self.demo = demo
        self.results: dict[int, TrackingResult] = demo_results() if demo else {}
        self.selected = 0
        self.scroll = 0
        self.show_all = False
        self.message = ""
        self.queue: queue.Queue = queue.Queue()
        self._refreshing = False
        self._last_auto = time.monotonic()
        self.http = HttpClient(timeout=cfg.settings.timeout)
        self.notifier = None
        if not demo and cfg.notifications.enabled and cfg.notifications.topic_url():
            try:
                self.notifier = NtfyNotifier(cfg.notifications, cfg, http=self.http)
            except Exception:
                self.notifier = None
        self._input = None
        self._input_idx = 0
        self._input_values: list[str] = []
        self._confirm_delete = False

    def run(self) -> int:
        return curses.wrapper(self._main)

    def _refresh(self, indices: list[int]) -> None:
        if self._refreshing or not indices:
            return
        self._refreshing = True
        self.message = "rafraîchissement…"

        def work():
            for i in indices:
                if self.demo:
                    self.queue.put((i, demo_results().get(i)))
                    continue
                try:
                    res = track_parcel(self.cfg.parcels[i], self.http)
                except Exception as exc:
                    res = TrackingResult(carrier=self.cfg.parcels[i].carrier, number=self.cfg.parcels[i].number, error=f"{type(exc).__name__}: {exc}", fetched_at=datetime.now())
                self.queue.put((i, res))
            self.queue.put(("done", None))

        threading.Thread(target=work, daemon=True).start()

    def _poll_queue(self) -> None:
        try:
            while True:
                key, value = self.queue.get_nowait()
                if key == "done":
                    self._refreshing = False
                    self._last_auto = time.monotonic()
                    self.message = f"mis à jour à {datetime.now().strftime('%H:%M:%S')}"
                elif value is not None:
                    self.results[key] = value
                    if self.notifier is not None and 0 <= key < len(self.cfg.parcels):
                        try:
                            sent = self.notifier.check_and_notify(self.cfg.parcels[key], value)
                            if sent:
                                self.message = f"🔔 {len(sent)} notification(s) envoyée(s) — {datetime.now().strftime('%H:%M:%S')}"
                            else:
                                self.message = f"mis à jour à {datetime.now().strftime('%H:%M:%S')}"
                        except Exception:
                            self.message = f"mis à jour à {datetime.now().strftime('%H:%M:%S')}"
                    else:
                        self.message = f"mis à jour à {datetime.now().strftime('%H:%M:%S')}"
        except queue.Empty:
            pass

    def _main(self, stdscr) -> int:
        curses.curs_set(0)
        stdscr.keypad(True)
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_GREEN, -1)
            curses.init_pair(2, curses.COLOR_RED, -1)
            curses.init_pair(3, curses.COLOR_CYAN, -1)
            curses.init_pair(4, curses.COLOR_YELLOW, -1)
        stdscr.timeout(400)
        if self.cfg.parcels:
            self._refresh(list(range(len(self.cfg.parcels))))
        while True:
            self._poll_queue()
            if not self.demo and self.cfg.settings.refresh_seconds > 0:
                if time.monotonic() - self._last_auto > self.cfg.settings.refresh_seconds and not self._refreshing:
                    self._refresh(list(range(len(self.cfg.parcels))))
            self._draw(stdscr)
            ch = stdscr.getch()
            if ch == -1:
                continue
            if self._input is not None:
                if self._handle_input(ch):
                    return 0
                continue
            if self._confirm_delete:
                if ch in (ord("o"), ord("O"), ord("y")):
                    self._do_delete()
                self._confirm_delete = False
                self.message = ""
                continue
            if ch in (ord("q"), 27):
                return 0
            elif ch in (curses.KEY_UP, ord("k")):
                self.selected = max(0, self.selected - 1)
                self.scroll = 0
            elif ch in (curses.KEY_DOWN, ord("j")):
                self.selected = min(max(0, len(self.cfg.parcels) - 1), self.selected + 1)
                self.scroll = 0
            elif ch == ord("g"):
                self.selected = 0
                self.scroll = 0
            elif ch == ord("G"):
                self.selected = max(0, len(self.cfg.parcels) - 1)
                self.scroll = 0
            elif ch == ord("r"):
                if self.cfg.parcels:
                    self._refresh([self.selected])
            elif ch == ord("R"):
                self._refresh(list(range(len(self.cfg.parcels))))
            elif ch == ord("h"):
                self.show_all = not self.show_all
                self.scroll = 0
            elif ch == ord("a"):
                self._start_add()
            elif ch == ord("d"):
                if self.cfg.parcels and not self.demo:
                    self._confirm_delete = True
                    p = self.cfg.parcels[self.selected]
                    self.message = f"supprimer « {p.display_label} » ({p.number}) ? o/n"
            elif ch == ord("?"):
                self.message = "aide : ↑/↓ choisir · r/R rafraîchir · h historique · a ajouter · d supprimer · q quitter"

    def _start_add(self) -> None:
        self._input = [label for label, _ in ADD_FIELDS]
        self._input_idx = 0
        self._input_values = [""] * len(ADD_FIELDS)

    def _handle_input(self, ch: int) -> bool:
        if ch == 27:
            self._input = None
            self.message = "ajout annulé"
            return False
        if ch in (curses.KEY_ENTER, 10, 13):
            value = self._input_value().strip()
            if not value and ADD_FIELDS[self._input_idx][1]:
                value = ADD_FIELDS[self._input_idx][1]
            if self._input_idx == 2 and not value:
                self.message = "le numéro de suivi est obligatoire (échap pour annuler)"
                return False
            if self._input_idx == 1 and value and value.lower() not in CARRIER_NAMES:
                self.message = f"transporteur inconnu : {value!r} (auto, colissimo, chronopost, mondial_relay, vinted_go)"
                return False
            if self._input_idx < len(self._input_values):
                self._input_values[self._input_idx] = value
            else:
                self._input_values.append(value)
            self._input_idx += 1
            if self._input_idx >= len(ADD_FIELDS):
                self._finish_add()
            return False
        if ch in (curses.KEY_BACKSPACE, 127, 8):
            if self._input_idx < len(self._input_values):
                self._input_values[self._input_idx] = self._input_values[self._input_idx][:-1]
            return False
        if 32 <= ch <= 126:
            if self._input_idx < len(self._input_values):
                self._input_values[self._input_idx] += chr(ch)
            else:
                self._input_values.append(chr(ch))
        return False

    def _finish_add(self) -> None:
        label, carrier, number, cp = (list(self._input_values) + ["", "", "", ""])[:4]
        self._input = None
        parcel = Parcel(number=number, carrier=carrier or "auto", label=label, cp=cp or None)
        if self.demo:
            self.cfg.parcels.append(parcel)
            self.selected = len(self.cfg.parcels) - 1
            self.message = f"ajouté (mode démo, non persisté) : {parcel.display_label} ({parcel.number})"
            self._refresh([self.selected])
            return
        path = self.cfg.path or str(default_config_path())
        try:
            append_parcel(Path(path), parcel)
            self.cfg = load_config(Path(path))
            self.selected = len(self.cfg.parcels) - 1
            self.message = f"✅ ajouté : {parcel.display_label} ({parcel.number})"
            self._refresh([self.selected])
        except Exception as exc:
            self.message = f"⚠ ajout impossible : {exc}"

    def _do_delete(self) -> None:
        if not self.cfg.path:
            self.message = "pas de fichier de config à modifier"
            return
        path = Path(self.cfg.path)
        parcel = self.cfg.parcels[self.selected]
        try:
            if remove_parcel(path, self.selected):
                self.cfg = load_config(path)
                self.selected = min(self.selected, max(0, len(self.cfg.parcels) - 1))
                self.results.pop(self.selected, None)
                self.message = f"🗑 supprimé : {parcel.display_label}"
            else:
                self.message = "échec de la suppression"
        except Exception as exc:
            self.message = f"⚠ suppression impossible : {exc}"

    def _draw(self, stdscr) -> None:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 10 or w < 60:
            self._safe_add(stdscr, 0, 0, "terminal trop petit (min 60x10)", curses.A_BOLD)
            stdscr.refresh()
            return
        last = self.cfg.settings.last_events
        header = f" colis-tui v{__version__} — {len(self.cfg.parcels)} colis — {datetime.now().strftime('%H:%M:%S')}"
        if self.demo:
            header += " — MODE DÉMO"
        self._safe_add(stdscr, 0, 0, header[: w - 1], curses.A_BOLD | curses.color_pair(3))
        left_w = max(30, min(42, w // 3))
        for y in range(1, h - 1):
            self._safe_add(stdscr, y, left_w - 1, "│")
        list_h = h - 2
        if not self.cfg.parcels:
            self._safe_add(stdscr, 2, 2, "Aucun colis.", curses.A_BOLD)
            self._safe_add(stdscr, 3, 2, "'a' pour en ajouter (ou remplis le fichier de config).")
        top = max(0, self.selected - list_h // 4)
        for i, parcel in enumerate(self.cfg.parcels):
            row = 1 + (i - top) * 2
            if row >= h - 2:
                break
            result = self.results.get(i)
            sel = i == self.selected
            attr = curses.A_REVERSE if sel else curses.A_NORMAL
            line1 = f"{'▸' if sel else ' '} {parcel.display_label}"[: left_w - 2]
            self._safe_add(stdscr, row, 0, line1.ljust(left_w - 2), attr | curses.A_BOLD if sel else attr)
            line2 = f"  {parcel.carrier} · {parcel.number[:14]} · {short_status(result)}"[: left_w - 2]
            color = 0
            if result is not None:
                if result.error:
                    color = curses.color_pair(2)
                elif result.delivered:
                    color = curses.color_pair(1)
            self._safe_add(stdscr, row + 1, 0, line2.ljust(left_w - 2), attr | color)
        self._draw_detail(stdscr, left_w, h, w, last)
        msg = self._input_prompt() if self._input is not None else self.message
        if self._input is not None:
            msg = (msg + "  [" + self._input_value() + "]")[: w - 1]
        self._safe_add(stdscr, h - 1, 0, msg.ljust(w - 1)[: w - 1], curses.A_REVERSE)
        stdscr.refresh()

    def _input_prompt(self) -> str:
        if self._input is None or self._input_idx >= len(self._input):
            return ""
        return f"{self._input[self._input_idx]} : "

    def _input_value(self) -> str:
        if self._input_idx < len(self._input_values):
            return self._input_values[self._input_idx]
        return ""

    def _draw_detail(self, stdscr, x0: int, h: int, w: int, last: int) -> None:
        if not self.cfg.parcels:
            return
        parcel = self.cfg.parcels[self.selected]
        result = self.results.get(self.selected)
        x = x0 + 1
        width = w - x - 1
        y = 1
        self._safe_add(stdscr, y, x, f"{parcel.display_label}".ljust(width)[:width], curses.A_BOLD)
        y += 1
        self._safe_add(stdscr, y, x, f"{result.carrier if result else parcel.carrier} · {parcel.number}".ljust(width)[:width], curses.color_pair(3))
        y += 1
        if result is None:
            self._safe_add(stdscr, y, x, "consultation en cours…".ljust(width)[:width])
            return
        if result.error:
            self._safe_add(stdscr, y, x, f"⚠ {result.error}".ljust(width)[:width], curses.color_pair(2) | curses.A_BOLD)
            y += 2
        else:
            status = result.status or "statut inconnu"
            attr = curses.color_pair(1) | curses.A_BOLD if result.delivered else curses.A_BOLD
            self._safe_add(stdscr, y, x, ("✅ " if result.delivered else "") + status, attr)
            y += 1
            if result.estimated_delivery:
                self._safe_add(stdscr, y, x, f"livraison estimée : {result.estimated_delivery}")
                y += 1
        events = result.events if result else []
        total = len(events)
        if total == 0 and not (result and result.error):
            self._safe_add(stdscr, y, x, "(aucun événement pour l'instant)")
            y += 1
        if total:
            shown = events if self.show_all else events[-last:]
            hidden = total - len(shown)
            last_n = events[-last:]
            title = (
                f"historique complet ({total} étapes, {last} dernières surlignées) — 'h' pour n'afficher que les {last} dernières"
                if self.show_all
                else f"{min(last, total)} dernières étapes sur {total} — 'h' pour tout l'historique"
            )
            self._safe_add(stdscr, y, x, title[:width], curses.A_DIM)
            y += 1
            visible_h = h - 2 - y
            start = max(0, len(shown) - visible_h - self.scroll) if not self.show_all else max(0, len(shown) - visible_h - self.scroll)
            for ev in shown[start:]:
                if y >= h - 2:
                    break
                highlight = ev in last_n
                marker = "» " if highlight else "  "
                place = f" — {ev.place}" if ev.place else ""
                line = f"{marker}{fmt_when(ev)}  {ev.label}{place}"
                attr = curses.A_REVERSE if highlight else curses.A_NORMAL
                self._safe_add(stdscr, y, x, line[:width].ljust(width), attr)
                y += 1
            if hidden > 0 and not self.show_all:
                self._safe_add(stdscr, y, x, f"… {hidden} étape(s) plus ancienne(s)", curses.A_DIM)
                y += 1
        if result.url:
            y += 1
            self._safe_add(stdscr, y, x, f"lien : {result.url}"[:width], curses.A_DIM)

    def _safe_add(self, win, y: int, x: int, text: str, attr: int = 0) -> None:
        try:
            h, w = win.getmaxyx()
            if 0 <= y < h and 0 <= x < w:
                win.addnstr(y, x, text, max(0, w - x - 1), attr)
        except curses.error:
            pass


def run_tui(cfg: Config, demo: bool = False) -> int:
    app = TuiApp(cfg, demo=demo)
    try:
        return app.run()
    except KeyboardInterrupt:
        return 0
