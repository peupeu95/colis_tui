from __future__ import annotations

from datetime import datetime

from .models import Event, Parcel, TrackingResult


def fmt_when(ev: Event) -> str:
    if ev.when is None:
        return "??/??/???? ??:??"
    return ev.when.strftime("%d/%m/%Y %H:%M")


def format_event(ev: Event, marker: str = "") -> str:
    place = f" — {ev.place}" if ev.place else ""
    return f"{marker}{fmt_when(ev)}  {ev.label}{place}"


def format_report(parcel: Parcel, result: TrackingResult, last: int = 3, show_all: bool = False) -> str:
    lines: list[str] = []
    title = f"📦 {parcel.display_label}   [{result.carrier}]  {result.number}"
    lines.append(title)
    if result.error:
        lines.append(f"   ⚠ erreur : {result.error}")
    else:
        status = result.status or "statut inconnu"
        if result.delivered:
            status = f"✅ livré — {status}"
        lines.append(f"   statut : {status}")
        if result.estimated_delivery:
            lines.append(f"   livraison estimée : {result.estimated_delivery}")
        events = result.events
        total = len(events)
        if total == 0:
            lines.append("   (aucun événement de suivi pour l'instant)")
        else:
            shown = events if show_all else events[-last:]
            hidden = total - len(shown)
            if show_all:
                lines.append(f"   historique complet ({total} étape(s)), {last} dernières marquées » :")
            else:
                lines.append(f"   {min(last, total)} dernière(s) étape(s) sur {total} :")
            last_n = events[-last:]
            for ev in shown:
                marker = "» " if ev in last_n else "  "
                lines.append("   " + format_event(ev, marker))
            if hidden > 0 and not show_all:
                lines.append(f"   … {hidden} étape(s) plus ancienne(s) (--all pour tout afficher)")
    if result.url:
        lines.append(f"   lien : {result.url}")
    if result.fetched_at:
        lines.append(f"   consulté le {result.fetched_at.strftime('%d/%m/%Y %H:%M:%S')}")
    return "\n".join(lines)


def short_status(result: TrackingResult | None) -> str:
    if result is None:
        return "…"
    if result.error:
        return f"⚠ {first_line(result.error)}"
    if result.delivered:
        return "✅ livré"
    if result.latest is not None:
        return first_line(result.latest.label)
    return "…"


def first_line(text: str) -> str:
    return text.splitlines()[0].strip()
