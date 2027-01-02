"""Weitere Beteiligte und Rückgriff in der Schadenakte: was die Sachbearbeitung und was der Kunde sieht."""
from ..modules.claims import recourse, recourse_journal as journal


def for_staff(db, claim_id):
    """Abschnitt der internen Schadenakte."""
    checks = journal.checks(db, claim_id)
    return {"parties": journal.parties(db, claim_id), "cases": [{key: case[key] for key in ("id", "number", "party_id", "state_label", "remaining")} for case in journal.of_claim(db, claim_id)],
            "check": checks[-1] if checks else None, "kinds": recourse.KINDS, "relations": recourse.RELATIONS, "liable": recourse.LIABLE}


def for_customer(db, claim_id):
    """Der Kunde sieht nur, was er selbst gemeldet hat. Ob und wen die App in Anspruch nimmt, steht nicht im Portal."""
    return {"parties": journal.reported_by_customer(db, claim_id), "kinds": recourse.KINDS, "relations": recourse.RELATIONS}
