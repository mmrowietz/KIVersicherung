"""Personaldatei (B26, Schritt 54): Wer wann anfängt und austritt. Die Regel vergibt nur die Rolle ``internal``, besondere Rechte nie."""
import re
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Rules:
    version: str
    roles: tuple[str, ...]
    largest_file: int


RULES = Rules("personal-konten-v1", roles=("internal",), largest_file=1000)
ACTOR = "Personalregel"
_NUMBER, _USER = re.compile(r"[A-Za-z0-9-]{1,40}"), re.compile(r"[a-z0-9._-]{3,80}")


def _day(value, label):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{label} wird als Datum benötigt.") from None


def records(data):
    """Prüft die ganze Datei, bevor etwas gespeichert wird. ``left_on`` ist der erste Tag ohne Zugang, ``None`` solange kein Austritt feststeht."""
    if not isinstance(data, list) or not 1 <= len(data) <= RULES.largest_file:
        raise ValueError(f"Die Personaldatei braucht 1 bis {RULES.largest_file} Einträge.")
    result = []
    for item in data:
        if not isinstance(item, dict) or set(item) - {"staff_number", "username", "starts_on", "left_on"} or not {"staff_number", "username", "starts_on"} <= set(item):
            raise ValueError("Je Person: staff_number, username, starts_on und optional left_on.")
        if not isinstance(item["staff_number"], str) or not _NUMBER.fullmatch(item["staff_number"]) or not isinstance(item["username"], str) or not _USER.fullmatch(item["username"]):
            raise ValueError("Personalnummer oder Benutzername haben eine unzulässige Form.")
        left = item.get("left_on") or None
        result.append({"staff_number": item["staff_number"], "username": item["username"], "starts_on": _day(item["starts_on"], "Der erste Tag"),
                       "left_on": left and _day(left, "Der Austrittstag")})
    for key in ("staff_number", "username"):
        if len({item[key] for item in result}) != len(result):
            raise ValueError("Personalnummern und Benutzernamen dürfen nur einmal vorkommen.")
    return result


def action(record, account, today):
    """``create``, ``disable``, ``clash`` oder ``None``. Konten von Kunden rührt die Regel nie an."""
    if account and "customer" in account["roles"]:
        return "clash"
    if record["left_on"] and record["left_on"] <= today:
        return "disable" if account and not account["disabled_at"] else None
    return "create" if not account and record["starts_on"] <= today else None
