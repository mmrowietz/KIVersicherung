"""Regel zum Wegfall des versicherten Risikos (§ 80 Abs. 2 VVG) und zur Mehrfachversicherung (§ 79 VVG). Der Kunde meldet beides selbst."""
from datetime import date, timedelta

VERSION = "risikowegfall-demo-v1"
LAPSED, DOUBLE = "risk_lapsed", "double_insurance"
KINDS = {LAPSED: "Das versicherte Risiko ist weggefallen", DOUBLE: "Ich war schon anders versichert"}
# Gründe, aus denen diese Sparte kein Risiko mehr trägt. Ein anderer Grund führt zur üblichen Kündigung.
REASONS = {"abroad": "Ich verlege meinen Wohnsitz dauerhaft ins Ausland", "other": "Ein anderer Grund"}
ORDINARY = "Ihren Vertrag können Sie weiterhin mit der üblichen Frist kündigen."


def _day(value, label):
    try:
        if not isinstance(value, str) or str(date.fromisoformat(value)) != value:
            raise ValueError
    except ValueError:
        raise ValueError(f"{label} muss ein gültiges Datum sein.") from None
    return value


def normalize(kind, facts):
    """Geprüfte Angaben der Meldung."""
    if kind not in tuple(KINDS):
        raise ValueError("Bitte wählen Sie, was sich geändert hat.")
    wanted = {"reason", "lapsed_on"} if kind == LAPSED else {"insurer", "other_start", "unaware"}
    if not isinstance(facts, dict) or set(facts) != wanted:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Felder.")
    if kind == LAPSED:
        if facts["reason"] not in tuple(REASONS):
            raise ValueError("Bitte wählen Sie einen Grund.")
        return {"reason": facts["reason"], "lapsed_on": _day(facts["lapsed_on"], "Der Tag")}
    insurer = facts["insurer"]
    if not isinstance(insurer, str) or not insurer.strip() or len(insurer) > 160:
        raise ValueError("Bitte nennen Sie den anderen Versicherer mit höchstens 160 Zeichen.")
    if type(facts["unaware"]) is not bool:
        raise ValueError("Bitte geben Sie an, ob Sie von der anderen Versicherung wussten.")
    return {"insurer": insurer.strip(), "other_start": _day(facts["other_start"], "Der Beginn des anderen Vertrags"), "unaware": facts["unaware"]}


def first_day(start, today):
    """Erster Tag ohne Vertrag, wenn er mit Ablauf von heute endet. Ein noch nicht begonnener Vertrag beginnt nicht."""
    return max(start, str(date.fromisoformat(today) + timedelta(days=1)))


def received_by(day):
    """Letzter Tag für den Eingang, wenn der Vertrag an ``day`` nicht mehr bestehen soll."""
    return str(date.fromisoformat(day) - timedelta(days=1))


def assess(kind, facts, concluded_on, start, today):
    """Erster Tag ohne Vertrag oder der Grund, aus dem die Meldung ihn nicht beendet."""
    first = first_day(start, today)
    if kind == LAPSED:
        if facts["reason"] == "other":
            return None, "Bei diesem Grund entfällt das versicherte Risiko nicht ohne Weiteres. " + ORDINARY
        return max(first, facts["lapsed_on"]), "Das versicherte Risiko fällt weg (§ 80 Abs. 2 VVG)."
    if facts["other_start"] > concluded_on:
        return None, "Der andere Vertrag begann erst nach Ihrem Vertrag bei uns. Aufheben lässt sich nur der später geschlossene (§ 79 Abs. 1 VVG). " + ORDINARY
    if not facts["unaware"]:
        return None, "Die Aufhebung setzt voraus, dass Sie beim Abschluss nichts von der doppelten Versicherung wussten (§ 79 Abs. 1 VVG). " + ORDINARY
    return first, "Der Kunde war ohne sein Wissen doppelt versichert (§ 79 Abs. 1 VVG)."
