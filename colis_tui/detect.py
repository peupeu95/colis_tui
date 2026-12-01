from __future__ import annotations

import re


def clean_number(number: str) -> str:
    return re.sub(r"[\s.-]", "", (number or "").strip()).upper()


def detect_carrier(number: str) -> str | None:
    n = clean_number(number)
    if not n:
        return None
    if re.fullmatch(r"\d{8}", n):
        return "mondial_relay"
    if re.fullmatch(r"\d{14}", n):
        return "dpd"
    if re.fullmatch(r"[A-Z]{2}\d{9}[A-Z]{2}", n):
        return "colissimo" if n.endswith("FR") else "colissimo"
    if re.fullmatch(r"[0-9][0-9A-Z]{12}", n):
        return "colissimo"
    if re.fullmatch(r"[A-Z]{2}\d{11,}[A-Z]{0,2}", n):
        return "chronopost"
    if re.fullmatch(r"\d{12,16}", n):
        return "chronopost"
    return None
