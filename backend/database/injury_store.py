"""Lesesicht auf Großschäden, Renten, Sachverständige und Gesundheitsakten. Gesundheitsdaten selbst liefert nur ``health_store``."""
from contextlib import closing

from . import clock, expert_store, health_store
from .claim_store import _LABELS, require_management
from .store import open_store
from ..auth import service as auth
from ..modules.billing.mandates import mask_iban
from ..modules.claims import repository
from ..modules.governance import journal as governance
from ..modules.injuries import annuities, experts, health, large_losses


def suitable():
    """Aktive Konten der internen Steuerung."""
    return sorted(user["username"] for user in auth.list_users() if not user["disabled_at"] and "internal" in user["effective"].split(","))


def _annuity(item):
    """Kontonummern nur maskiert."""
    return dict(item, iban=item["iban"] and mask_iban(item["iban"]), decisions=[dict(entry, iban=entry["iban"] and mask_iban(entry["iban"])) for entry in item["decisions"]],
                open_decision=item["open_decision"] and dict(item["open_decision"], iban=item["open_decision"]["iban"] and mask_iban(item["open_decision"]["iban"])))


def _total(db, claim, today):
    return large_losses.benefit(claim["items"]) + annuities.capital(db, claim["id"], today)


def overview(actor, oversight, path=None):
    """``oversight``: Geschäftsleitung, Revision oder Recht. Nur sie sehen das Protokoll der Zugriffe."""
    today = clock.today()
    with closing(open_store(path)) as db:
        ids = [row[0] for row in db.execute("""SELECT claim_id FROM claim_large_losses UNION SELECT claim_id FROM annuities UNION SELECT claim_id FROM expert_commissions
            UNION SELECT claim_id FROM claim_items WHERE damage_kind = 'personal_injury'""")]
        found = []
        for claim in repository.listed(db, ids):
            total, resolutions = _total(db, claim, today), large_losses.of_claim(db, claim["id"])
            found.append({"id": claim["id"], "number": claim["number"], "occurred_on": claim["occurred_on"], "total": f"{total:.2f}", "large": total > large_losses.RULES.threshold or bool(resolutions),
                          "waiting": any(item["state"] == "open" for item in resolutions), "annuities": [item["number"] for item in annuities.of_claim(db, claim["id"], today)],
                          "injury": any(item["damage_kind"] == health_store.INJURY for item in claim["items"])})
        listed, circle, actuary = [_annuity(item) for item in annuities.listed(db, today)], expert_store.listed(db), governance.holder(db, "actuarial", today)
        open_ones = [{key: item[key] for key in ("number", "claim_id", "claim_number", "expert_name", "due_on")} for item in experts.open_ones(db)]
    return {"claims": sorted(found, key=lambda item: item["number"], reverse=True), "annuities": listed, "experts": circle, "commissions": open_ones, "fields": experts.FIELDS, "threshold": str(large_losses.RULES.threshold),
            "actuary": actuary, "admissions": health_store.admissions(), "suitable": suitable(), "access": health_store.access_log() if oversight else None}


def of_claim(claim_id, actor, path=None):
    """Alles zu einem Schaden, ohne Gesundheitsdaten und ohne deren Öffnen auszulösen."""
    today = clock.today()
    with closing(open_store(path)) as db:
        claim = repository.get(db, claim_id)
        total, files, staff = _total(db, claim, today), health_store.status(claim_id), health_store.admissions()["staff"]
        blocked = None
        try:
            require_management(db, claim, clock.utc_now())
        except ValueError as error:
            blocked = str(error)
        return {
            "id": claim_id, "number": claim["number"], "occurred_on": claim["occurred_on"], "reviewer": claim["reviewer"], "total": f"{total:.2f}", "threshold": str(large_losses.RULES.threshold),
            "approved": f"{large_losses.approved(db, claim_id):.2f}", "blocked": blocked, "large_losses": large_losses.of_claim(db, claim_id),
            "items": [{"position": item["position"], "label": _LABELS.get(item["damage_kind"], item["damage_kind"]), "injury": item["damage_kind"] == health_store.INJURY, "insured": item["outcome"] == "insured",
                       "granted": (item["decision"] or item["advance"] or {}).get("amount"), "paid": item["paid"], "coverage_limit": item["coverage_limit"], "file": files.get(item["position"]),
                       "readable": actor in files.get(item["position"], {}).get("members", ())} for item in claim["items"]],
            "annuities": [_annuity(item) for item in annuities.of_claim(db, claim_id, today)], "actuary": governance.holder(db, "actuarial", today), "commissions": experts.of_claim(db, claim_id),
            "fields": experts.FIELDS, "questions": experts.QUESTIONS, "findings": experts.FINDINGS, "max_fee": str(experts.RULES.max_fee), "reviews": annuities.REVIEWS,
            "admitted": actor in staff, "staff": staff, "entries": health.ENTRIES, "scopes": health.SCOPES, "notice": health.NOTICE}
