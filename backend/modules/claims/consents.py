"""Einwilligung, dass eine KI ohne Person über einen Schaden entscheidet (Art. 22 Abs. 2 Buchst. c DSGVO): Texte, Regel und Protokoll.

Es gibt noch keine solche Entscheidung. Wer sie baut, prüft ``of_claim`` und braucht vorher eine neue Textfassung.
"""
import json

from ...database.clock import business_day

RULESET = "instant-decision-consent-demo-v1"
CURRENT = "sofortentscheidung-demo-v2"

# Alte Fassungen bleiben stehen. Sie belegen, wozu ein Kunde eingewilligt hat.
NOTICES = {
    "sofortentscheidung-demo-v1": {
        "summary": (
            "Eine KI entscheidet dann sofort und ohne eine Person über Ihren Schaden. Sie kann die Leistung zusagen, kürzen oder ablehnen.",
            "Ihre Einwilligung ist freiwillig. Ohne sie entscheidet eine Person, Nachteile haben Sie dadurch nicht. Sie können jede Entscheidung der KI von einer Person prüfen lassen.",
            "Die Sofortbearbeitung ist noch nicht in Betrieb. Bis dahin entscheidet immer eine Person. Vor dem Start fragen wir Sie erneut.",
        ),
        "details": (
            "Die KI wertet Ihre Meldung, Ihre Antworten und Ihren Vertrag aus. Sie erfahren die Gründe jeder Entscheidung.",
            "Sind Sie nicht einverstanden, teilen Sie uns Ihre Sicht mit und verlangen die Prüfung durch eine Person. Sie prüft den Fall neu und kann anders entscheiden.",
            "Personenschäden und Gesundheitsdaten entscheidet immer eine Person.",
            "Sie können die Einwilligung jederzeit für die Zukunft zurücknehmen, im Portal oder über uns. Bis dahin getroffene Entscheidungen bleiben bestehen, eine Prüfung können Sie weiter verlangen.",
            "Für Kündigungen gilt die Einwilligung nicht.",
        ),
    },
    # Seit Schritt 52 kann eine feste Regel kleine Schäden ohne Einwilligung voll zusagen. Eine KI entscheidet weiterhin nicht.
    "sofortentscheidung-demo-v2": {
        "summary": (
            "Eine KI entscheidet dann sofort und ohne eine Person über Ihren Schaden. Sie kann die Leistung zusagen, kürzen oder ablehnen.",
            "Ihre Einwilligung ist freiwillig. Ohne sie entscheidet keine KI, Nachteile haben Sie dadurch nicht. Sie können jede Entscheidung der KI von einer Person prüfen lassen.",
            "Die Sofortbearbeitung ist noch nicht in Betrieb. Bis dahin entscheidet keine KI über Ihren Schaden. Vor dem Start fragen wir Sie erneut.",
        ),
        "details": (
            "Die KI wertet Ihre Meldung, Ihre Antworten und Ihren Vertrag aus. Sie erfahren die Gründe jeder Entscheidung.",
            "Sind Sie nicht einverstanden, teilen Sie uns Ihre Sicht mit und verlangen die Prüfung durch eine Person. Sie prüft den Fall neu und kann anders entscheiden.",
            "Personenschäden und Gesundheitsdaten entscheidet immer eine Person.",
            "Unabhängig von der Einwilligung kann eine feste Regel eindeutige kleine Sachschäden voll zusagen. Sie ist keine KI, lehnt nie ab und kürzt nie.",
            "Sie können die Einwilligung jederzeit für die Zukunft zurücknehmen, im Portal oder über uns. Bis dahin getroffene Entscheidungen bleiben bestehen, eine Prüfung können Sie weiter verlangen.",
            "Für Kündigungen gilt die Einwilligung nicht.",
        ),
    },
}
_MEMBERS = "customer_id IN (SELECT value FROM json_each(?))"


def notice():
    return {"version": CURRENT, **{key: list(lines) for key, lines in NOTICES[CURRENT].items()}}


def require_notice(version):
    """Ohne die geltende Textfassung wäre nicht belegt, worüber der Kunde informiert war."""
    if version != CURRENT:
        raise ValueError("Der Hinweistext hat sich geändert. Bitte die Seite neu laden und den Text erneut lesen.")


def _state(row):
    given = bool(row and row["granted"])
    return {"granted": given and row["notice_version"] == CURRENT, "outdated": given and row["notice_version"] != CURRENT,
            "since": row["recorded_at"] if row else None, "origin": row["origin"] if row else None}


def setting(db, members):
    """Allgemeine Einstellung. Nach einer Zusammenführung zählt die letzte Wahl aller Datensätze."""
    return _state(db.execute(f"SELECT * FROM instant_decision_consents WHERE claim_id IS NULL AND {_MEMBERS} ORDER BY id DESC LIMIT 1",
                             (json.dumps(list(members)),)).fetchone())


def of_claim(db, claim_id):
    return _state(db.execute("SELECT * FROM instant_decision_consents WHERE claim_id = ? ORDER BY id DESC LIMIT 1", (claim_id,)).fetchone())


def given_claims(db, members):
    """Schäden mit einer nicht widerrufenen Einwilligung, gleich nach welcher Textfassung."""
    return [row[0] for row in db.execute(f"""SELECT claim_id FROM instant_decision_consents WHERE id IN (
        SELECT MAX(id) FROM instant_decision_consents WHERE claim_id IS NOT NULL AND {_MEMBERS} GROUP BY claim_id) AND granted = 1 ORDER BY id""",
                                         (json.dumps(list(members)),))]


def history(db, members):
    return [dict(row, granted=bool(row["granted"])) for row in db.execute(f"""
        SELECT i.granted, i.origin, i.channel, i.reason, i.notice_version, i.recorded_by, i.recorded_at, c.number AS claim_number
        FROM instant_decision_consents i LEFT JOIN claims c ON c.id = i.claim_id WHERE i.{_MEMBERS} ORDER BY i.id DESC""", (json.dumps(list(members)),))]


def record(db, customer_id, claim_id, granted, origin, actor, recorded, reason=None):
    """``origin`` nennt, ob die Wahl aus der allgemeinen Einstellung folgt oder den Schaden betrifft. Eine Begründung gibt es nur bei Mitarbeitenden."""
    values = {"customer_id": customer_id, "claim_id": claim_id, "granted": int(granted), "origin": origin, "channel": "internal" if reason else "portal",
              "reason": reason, "notice_version": CURRENT, "ruleset": RULESET, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO instant_decision_consents ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))
