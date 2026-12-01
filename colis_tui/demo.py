from __future__ import annotations

from datetime import datetime, timedelta

from .models import Config, Event, Parcel, Settings, TrackingResult


def demo_config() -> Config:
    cfg = Config(path=None)
    cfg.settings = Settings(refresh_seconds=0, last_events=3, timeout=15.0)
    cfg.parcels = [
        Parcel(number="6A12345678901", carrier="colissimo", label="Vinted — robe bleue"),
        Parcel(number="AB12345678901FR", carrier="chronopost", label="Commande Amazon"),
        Parcel(number="12345678", carrier="mondial_relay", label="Colis point relais", cp="75001"),
        Parcel(number="6H98765432109", carrier="vinted_go", label="Vinted Go — baskets"),
    ]
    return cfg


def demo_results() -> dict[int, TrackingResult]:
    now = datetime.now().replace(microsecond=0)

    def ev(days_ago: float, hour: int, minute: int, label: str, place: str | None = None, code: str | None = None) -> Event:
        when = (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute)
        return Event(when=when, label=label, place=place, code=code)

    colissimo = TrackingResult(
        carrier="colissimo",
        number="6A12345678901",
        status="Votre colis est livré à l'adresse indiquée.",
        status_code="DESLIVD",
        delivered=True,
        url="https://www.laposte.fr/outils/suivre-vos-envois?code=6A12345678901",
        fetched_at=now,
        events=[
            ev(3, 21, 22, "Votre colis va bientôt nous être confié !", code="EXPANN"),
            ev(2, 9, 12, "Votre colis est pris en charge.", "Centre de tri Lyon", code="ACHNAT"),
            ev(1, 7, 45, "Votre colis est en cours d'acheminement.", "Hub Roissy", code="ACHERI"),
            ev(0, 8, 30, "Votre colis est dans le site de livraison qui dessert votre adresse.", code="DISTOU"),
            ev(0, 11, 5, "Votre colis est livré à l'adresse indiquée.", "Paris 75001", code="DESLIVD"),
        ],
    )
    chronopost = TrackingResult(
        carrier="chronopost",
        number="AB12345678901FR",
        status="Votre colis est en livraison aujourd'hui.",
        status_code="MD1",
        delivered=False,
        estimated_delivery=now.strftime("%Y-%m-%d"),
        url="https://www.laposte.fr/outils/suivre-vos-envois?code=AB12345678901FR",
        fetched_at=now,
        events=[
            ev(2, 18, 2, "Colis pris en charge par Chronopost.", "Agence Chronopost Marseille", code="PC1"),
            ev(1, 5, 41, "Colis arrivé au hub de tri.", "Hub Chronopost Gennevilliers", code="ET1"),
            ev(0, 6, 15, "Colis en livraison.", "Tournée Paris Ouest", code="MD1"),
        ],
    )
    mondial = TrackingResult(
        carrier="mondial_relay",
        number="12345678",
        status="Colis disponible au point relais",
        delivered=False,
        url="https://www.mondialrelay.com/ww2/public/mr_suivi.aspx?cab=12345678",
        fetched_at=now,
        events=[
            ev(4, 10, 3, "Colis pris en charge au point relais d'expédition.", "Point Relais n°12345"),
            ev(3, 2, 14, "Colis arrivé au hub de tri.", "Hub MR Lille"),
            ev(1, 22, 50, "Colis arrivé au point relais de destination.", "Point Relais n°67890 — Paris 1er"),
            ev(1, 22, 51, "Colis disponible pour retrait au point relais.", "Point Relais n°67890 — Paris 1er"),
        ],
    )
    vinted = TrackingResult(
        carrier="vinted_go → colissimo",
        number="6H98765432109",
        status="Votre colis est en cours d'acheminement.",
        status_code="ACHERI",
        delivered=False,
        url="https://vintedgo.com/fr/tracking?country=fr&region=europe",
        fetched_at=now,
        events=[
            ev(1, 20, 11, "Étiquette créée, en attente de prise en charge.", code="EXPANN"),
            ev(1, 8, 47, "Colis pris en charge.", "Consigne Vinted Go", code="ACHNAT"),
            ev(0, 9, 26, "Votre colis est en cours d'acheminement.", "Plateforme Colissimo", code="ACHERI"),
        ],
    )
    return {0: colissimo, 1: chronopost, 2: mondial, 3: vinted}
