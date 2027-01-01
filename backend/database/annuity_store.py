"""Renten: Festsetzung, Rückstellung, Freigabe, Raten im Tageslauf und regelmäßige Prüfung, je in einer Transaktion."""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from . import clock, payout_store, sanctions_store, settlement
from .claim_store import _item, require_current_cover, write_claim
from .store import open_store
from ..modules.billing.mandates import normalize_iban
from ..modules.claims import models, repository
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.documents import service as documents
from ..modules.governance import journal as governance
from ..modules.injuries import annuities, large_losses

RULES, INJURY = annuities.RULES, "personal_injury"


class UnknownAnnuity(LookupError):
    pass


def _insert(db, table, values, actor, recorded):
    return governance.insert(db, table, values, actor, recorded)


def _monthly(value):
    amount = models.amount(value, "Der Betrag im Monat")
    if amount is None or Decimal(amount) <= 0:
        raise ValueError("Der Betrag im Monat liegt über null.")
    return f"{Decimal(amount) * RULES.months:.2f}"


def _reason(value):
    return models.text(value, "Die Begründung", models.MAX_ITEM, required=True)


def propose(claim_id, position, recipient_name, iban, monthly, starts_on, ends_on, reason, actor, path=None):
    """Setzt eine Rente fest. Sie wirkt erst nach bestätigter Rückstellung und Freigabe durch eine weitere Person."""
    name, iban, amount, reason = models.text(recipient_name, "Der Name der verletzten Person", models.MAX_SHORT, required=True), normalize_iban(iban), _monthly(monthly), _reason(reason)
    starts_on, ends_on = clock.effective_date(starts_on), clock.effective_date(ends_on) if ends_on else None

    def action(db, claim, members, recorded):
        today, item = clock.business_day(recorded), _item(claim, position)
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
        if item["damage_kind"] != INJURY or item["outcome"] != "insured" or item["finding"]["outcome"] == "review":
            raise ValueError("Eine Rente setzt einen versicherten Personenschaden mit bestätigter Leistung voraus.")
        require_current_cover(db, claim, item)
        if not claim["occurred_on"] <= starts_on <= annuities.after(today, RULES.review_months) or starts_on < annuities.after(today, -12 * RULES.backlog_years):
            raise ValueError("Der Beginn liegt zwischen dem Schadentag und höchstens einem Jahr in der Zukunft.")
        if ends_on and not annuities.whole_periods(starts_on, ends_on):
            raise ValueError(f"Gezahlt wird für je {RULES.months} Monate im Voraus. Das Ende ist der letzte Tag eines solchen Zeitraums, zum Beispiel {annuities.before(annuities.after(starts_on, 12))}.")
        if any(known["item_id"] == item["id"] and known["state"] == "proposed" for known in annuities.of_claim(db, claim_id, today)):
            raise ValueError("Zu diesem Teilschaden wartet schon eine Rente auf die Freigabe.")
        count = db.execute("SELECT COUNT(*) FROM annuities WHERE number LIKE ?", (f"RNT-{today[:4]}-%",)).fetchone()[0]
        number = _insert(db, "annuities", {"number": f"RNT-{today[:4]}-{count + 1:06d}", "claim_id": claim_id, "item_id": item["id"], "recipient_name": name,
                                           "currency": item["currency"], "ruleset": RULES.version}, actor, recorded)
        _insert(db, "annuity_decisions", {"annuity_id": number, "kind": "grant", "amount": amount, "iban": iban, "starts_on": starts_on, "ends_on": ends_on, "reason": reason}, actor, recorded)
    write_claim(claim_id, action, path=path)


def _write(annuity_id, action, path):
    """``action`` erhält Rente, Schaden, heutigen Tag und Zeitpunkt."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        item = annuities.find(db, annuity_id, today)
        if item is None:
            raise UnknownAnnuity("Rente nicht gefunden.")
        claim = repository.get(db, item["claim_id"])
        measures.require_unrestricted(db, claim["customer_id"])
        action(db, item, claim, today, recorded)
        return annuities.find(db, annuity_id, today)


def change(annuity_id, kind, reason, actor, monthly=None, iban=None, starts_on=None, ends_on=None, path=None):
    """Neuer Betrag oder neues Konto ab einer künftigen Rate, oder das Ende. Beides entscheidet eine Person, eine zweite gibt frei."""
    if kind not in ("change", "end"):
        raise ValueError("Bitte „Änderung“ oder „Beendigung“ wählen.")
    reason = _reason(reason)
    if kind == "change":
        if ends_on:
            raise ValueError("Zu einer Änderung gehört kein Ende.")
        values = {"amount": _monthly(monthly), "iban": normalize_iban(iban), "starts_on": clock.effective_date(starts_on), "ends_on": None}
    else:
        if monthly or iban or starts_on:
            raise ValueError("Zu einer Beendigung gehört nur der letzte Tag.")
        values = {"amount": None, "iban": None, "starts_on": None, "ends_on": clock.effective_date(ends_on)}

    def action(db, item, claim, today, recorded):
        if item["state"] != "running":
            raise ValueError("Nur eine laufende Rente lässt sich ändern.")
        if item["open_decision"]:
            raise ValueError("Zu dieser Rente wartet schon eine Entscheidung auf die Freigabe.")
        if kind == "change" and not (item["next_due"] and values["starts_on"] >= item["next_due"]):
            raise ValueError(f"Eine Änderung gilt frühestens ab der nächsten offenen Rate am {item['next_due']}." if item["next_due"] else "Es folgt keine weitere Rate.")
        if kind == "end" and (values["ends_on"] < item["starts_on"] or item["ends_on"] and values["ends_on"] >= item["ends_on"]):
            raise ValueError("Der letzte Tag liegt zwischen dem Beginn und dem bisherigen Ende der Rente.")
        _insert(db, "annuity_decisions", {"annuity_id": annuity_id, "kind": kind, **values, "reason": reason}, actor, recorded)
    return _write(annuity_id, action, path)


def confirm_reserve(annuity_id, amount, note, actor, path=None):
    """Rückstellung nach § 162 VAG: bestätigt nur die Person im Amt der Versicherungsmathematik, nie wer die Rente festgesetzt hat."""
    value, note = models.amount(amount, "Die Rückstellung"), models.text(note, "Rechnungsgrundlage und Verfahren", models.MAX_ITEM, required=True)
    if value is None or Decimal(value) <= 0:
        raise ValueError("Die Rückstellung liegt über null.")

    def action(db, item, claim, today, recorded):
        if governance.holder(db, "actuarial", today) != actor:
            raise ValueError("Die Rückstellung bestätigt die Person, die für die Versicherungsmathematik bestellt ist.")
        if item["state"] not in ("proposed", "running"):
            raise ValueError("Zu dieser Rente ist keine Rückstellung mehr nötig.")
        decision = item["open_decision"] if item["open_decision"] and item["open_decision"]["kind"] != "end" else None
        if decision and decision["recorded_by"] == actor:
            raise ValueError("Wer die Rente festgesetzt hat, bestätigt nicht selbst die Rückstellung.")
        _insert(db, "annuity_reserves", {"annuity_id": annuity_id, "decision_id": decision and decision["id"], "amount": value, "note": note}, actor, recorded)
    return _write(annuity_id, action, path)


def _require_limits(db, item, claim, reserve, today, recorded):
    """Großschadengrenze und Leistungsgrenze mit Rente, bisherigen Raten und allen übrigen Leistungen."""
    paid = sum((Decimal(entry["amount"]) for entry in item["payments"]), Decimal(0))
    total = large_losses.benefit(claim["items"]) + annuities.capital(db, claim["id"], today, skip=item["id"]) + Decimal(reserve["amount"]) + paid
    large_losses.require(db, claim, total)
    part = next(entry for entry in claim["items"] if entry["id"] == item["item_id"])
    if part["outcome"] != "insured":
        raise ValueError("Der Versicherungsschutz zu diesem Teilschaden ist entfallen.")
    require_current_cover(db, claim, part)
    same = {entry["id"] for entry in claim["items"] if entry["coverage_id"] == part["coverage_id"]}
    others = annuities.capital(db, claim["id"], today, skip=item["id"], items=same)
    used = large_losses.benefit([entry for entry in claim["items"] if entry["id"] in same]) + others + Decimal(reserve["amount"]) + paid
    if part["coverage_limit"] is not None and used > Decimal(part["coverage_limit"]):
        raise ValueError(f"Mit dieser Rente überschreiten die Leistungen von zusammen {used:.2f} die Leistungsgrenze von {part['coverage_limit']} {item['currency']} je Schaden.")


def decide(annuity_id, decision_id, outcome, reason, actor, path=None):
    """Freigabe oder Ablehnung durch eine weitere Person, die weder festgesetzt noch die Rückstellung bestätigt hat."""
    if outcome not in tuple(annuities.OUTCOMES):
        raise ValueError("Bitte „Freigeben“ oder „Ablehnen“ wählen.")
    reason = models.text(reason, "Die Begründung", models.MAX_ITEM, required=outcome == "rejected")

    def action(db, item, claim, today, recorded):
        decision = item["open_decision"]
        if decision is None or decision["id"] != decision_id:
            raise ValueError("Diese Entscheidung ist nicht mehr offen. Bitte die Seite neu laden.")
        if decision["recorded_by"] == actor:
            raise ValueError("Die Freigabe benötigt eine zweite Person.")
        if outcome == "approved" and decision["kind"] != "end":
            reserve = next((entry for entry in item["reserves"] if entry["decision_id"] == decision_id), None)
            if reserve is None:
                raise ValueError("Vorher bestätigt die Versicherungsmathematik die Rückstellung.")
            if reserve["recorded_by"] == actor:
                raise ValueError("Wer die Rückstellung bestätigt hat, gibt die Rente nicht frei.")
            _require_limits(db, item, claim, reserve, today, recorded)
        _insert(db, "annuity_approvals", {"decision_id": decision_id, "outcome": outcome, "reason": reason if outcome == "rejected" else None}, actor, recorded)
        if outcome == "approved":
            documents.create_annuity_document(db, claim, item, decision, settlement.recipient(db, claim["customer_id"]), recorded)
    return _write(annuity_id, action, path)


def review(annuity_id, alive_on, outcome, reason, next_on, actor, path=None):
    """Regelmäßige Prüfung mit Lebensnachweis. Die App ändert danach nichts von selbst."""
    if outcome not in tuple(annuities.REVIEWS):
        raise ValueError("Bitte ein Ergebnis der Prüfung wählen.")
    reason, alive_on, next_on = _reason(reason), clock.effective_date(alive_on), clock.effective_date(next_on)

    def action(db, item, claim, today, recorded):
        if item["state"] != "running":
            raise ValueError("Zu prüfen sind nur laufende Renten.")
        if not str(date.fromisoformat(today) - timedelta(days=RULES.proof_days)) <= alive_on <= today:
            raise ValueError(f"Der Lebensnachweis ist höchstens {RULES.proof_days} Tage alt.")
        if not today < next_on <= annuities.after(today, RULES.review_months):
            raise ValueError(f"Die nächste Prüfung folgt spätestens nach {RULES.review_months} Monaten.")
        _insert(db, "annuity_reviews", {"annuity_id": annuity_id, "alive_on": alive_on, "outcome": outcome, "reason": reason, "next_on": next_on, "ruleset": RULES.version}, actor, recorded)
    return _write(annuity_id, action, path)


def _pay(annuity_id, due_on, path):
    """Eine Rate mit Sanktionsprüfung und Auftrag. Eine schon gezahlte Rate entsteht nicht noch einmal."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        item = annuities.find(db, annuity_id, today)
        entry = dict(annuities.open_rates(item, today)).get(due_on)
        if entry is None:
            return False
        number = str(uuid4())
        payout_store.order_annuity(db, item, repository.get(db, item["claim_id"]), entry, number, annuities.ACTOR, recorded)
        _insert(db, "annuity_payments", {"id": number, "annuity_id": annuity_id, "decision_id": entry["id"], "due_on": due_on, "amount": entry["amount"],
                                         "currency": item["currency"], "ruleset": RULES.version}, annuities.ACTOR, recorded)
        return True


def pay_due(today=None, path=None):
    """Zahlt alle fälligen Raten. Eine angehaltene Zahlung versucht der nächste Lauf erneut."""
    today = today or clock.today()
    with closing(open_store(path)) as db:
        due = [(item["id"], day) for item in annuities.listed(db, today) if item["state"] in ("running", "ended") for day, _ in annuities.open_rates(item, today)]
    created = failed = 0
    for annuity_id, day in due:
        try:
            created += sanctions_store.guarded(path, lambda: _pay(annuity_id, day, path))
        except ValueError as error:
            print(f"Rente {annuity_id}, Rate {day}: {type(error).__name__}")
            failed += 1
    return len(due), created, failed


def problems(db, today):
    """Was im Arbeitskorb steht: fehlende Rückstellung, Freigabe, anstehende Prüfung und entfallene Deckung."""
    for item in annuities.listed(db, today):
        decision, title = item["open_decision"], f"Rente {item['number']}, Schaden {item['claim_number']}"
        if decision:
            ready = decision["kind"] == "end" or any(entry["decision_id"] == decision["id"] for entry in item["reserves"])
            yield f"{item['id']}-decision", title, "Eine weitere Person gibt die Entscheidung frei." if ready else "Die Versicherungsmathematik bestätigt die Rückstellung.", None, item["claim_id"]
        if item["state"] == "running":
            yield from _running_problems(db, item, title, today)


def _running_problems(db, item, title, today):
    if item["review_due"] <= annuities.after(today, 1):
        yield f"{item['id']}-review", title, "Eine Person prüft Lebensnachweis und Höhe der Rente.", item["review_due"], item["claim_id"]
    if item["reserve"] and annuities.after(clock.business_day(item["reserve"]["recorded_at"]), RULES.review_months) <= today:
        yield f"{item['id']}-reserve", title, "Die Rückstellung ist älter als ein Jahr. Die Versicherungsmathematik bestätigt sie neu.", None, item["claim_id"]
    part = next(entry for entry in repository.get(db, item["claim_id"])["items"] if entry["id"] == item["item_id"])
    if part["outcome"] != "insured":
        yield f"{item['id']}-cover", title, "Der Versicherungsschutz wurde neu beurteilt und fehlt jetzt. Die Rente läuft weiter, bis eine Person entscheidet.", None, item["claim_id"]
