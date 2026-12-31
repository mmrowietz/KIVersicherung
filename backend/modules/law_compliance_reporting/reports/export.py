"""Bericht als CSV für Tabellenprogramme: Semikolon, Dezimalkomma und UTF-8 mit Kennung."""
import csv
import io

from . import figures

TOTAL = "Gesamt"
HEADER = ("Quartal", "Fassung", "Stand", "Kenntnisstand (UTC)", "Regelversion", "Bereich", "Kennung", "Kennzahl", "Sparte", "Einheit", "Wert", "Vorquartal")


def decimal(value, unit):
    """Cent als Betrag mit Komma, Anzahlen unverändert."""
    if unit == figures.COUNT:
        return str(value)
    return f"{'-' if value < 0 else ''}{abs(value) // 100},{abs(value) % 100:02d}"


def totals(rows):
    """Summe je Kennzahl über alle Sparten, in der Reihenfolge des Berichts."""
    result = {}
    for row in rows:
        total = result.setdefault(row["code"], {**row, "product": None, "value": 0, "previous": 0})
        total["value"] += row["value"]
        total["previous"] += row["previous"]
    return list(result.values())


def csv_file(report):
    content, target = report["content"], io.StringIO()
    writer = csv.writer(target, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for total in totals(content["figures"]):
        for row in (total, *(item for item in content["figures"] if item["code"] == total["code"])):
            line = TOTAL if row["product"] is None else content["lines"][row["product"]]
            writer.writerow((report["quarter"], report["version"], report["state_label"], report["known_at"], report["ruleset"], figures.SECTIONS[row["section"]], row["code"], row["label"],
                             line, "Anzahl" if row["unit"] == figures.COUNT else content["currency"], decimal(row["value"], row["unit"]), decimal(row["previous"], row["unit"])))
    return target.getvalue().encode("utf-8-sig")


def file_name(report):
    return f"quartalsbericht-{report['quarter']}-fassung-{report['version']}{'' if report['state'] == 'approved' else '-nicht-freigegeben'}.csv"
