"""Auskunft, Löschersuchen und Einschränkung auf Verlangen im Kundenportal (Art. 15, 17 und 18 DSGVO).

Eine Regel erledigt den Normalfall sofort. Sie lehnt nie ab: Was sie nicht zusagen kann, geht als Anliegen an eine Person. Der zweite
Faktor ist vorher geprüft, siehe ``confirmation_store``.
"""
import hashlib
import json
from contextlib import closing

from . import clock, conversation_store, experiment_store, settlement
from .store import open_store
from ..auth import service as auth
from ..modules.billing.payments import text_input
from ..modules.customers import identity
from ..modules.customers.privacy import information, inventory, measures, retention
from ..modules.customers.self_service import REQUESTS as RULES
from ..modules.customers.self_service import RESTRICTION_GROUNDS
from ..modules.documents import customer_letters
from ..modules.followups import journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import OWN_REQUESTS as PROCESS

PROVISIONS = {"disclosure": "Art. 12, 15 DSGVO", "erasure": "Art. 12, 17 DSGVO", "restriction": "Art. 18 DSGVO"}
HELD = "Regel angehalten oder nicht freigegeben"
FROM_PORTAL = "Im Kundenportal beantragt"


class _Case:
    """Ein Verlangen des Kunden innerhalb einer Schreibtransaktion."""

    def __init__(self, db, customer_id, kind, actor):
        self.db, self.kind, self.actor, self.recorded = db, kind, actor, clock.utc_now()
        self.root = identity.canonical(db, customer_id)
        measures.require_open(db, self.root)
        self.held = [] if oversight.may_run(db, PROCESS, RULES.version) else [HELD]

    def blockers(self):
        """Was gegen eine sofortige Löschung oder Einschränkung spricht. Ohne Eintrag darf die Regel zusagen."""
        units = retention.customer_units(self.db, self.root, clock.business_day(self.recorded))
        return self.held + sorted({unit.blocked for unit in units if unit.blocked and unit.blocked != retention.DEPENDENT}), units[-1].erasable_from

    def decide(self, outcome, summary, inputs):
        journal.record(self.db, PROCESS, RULES.version, "customer", self.root, outcome, summary, {"request": self.kind, **inputs},
                       PROVISIONS[self.kind], self.recorded, customer_id=self.root)

    def refer(self, subject, content, summary, inputs):
        conversation_id = conversation_store.open_in(self.db, self.root, "general", subject, content, self.actor, self.recorded)
        self.decide("referred", summary, inputs | {"conversation_id": conversation_id})
        return conversation_id

    def request(self, outcome, details, reason=FROM_PORTAL):
        measures.record_request(self.db, self.root, self.kind, outcome, RULES.version, reason, details, self.actor, self.recorded)


def _write(customer_id, kind, actor, path, action):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(_Case(db, customer_id, kind, actor))


def own_privacy(customer_id, path=None):
    """Was das Portal vor einem Ersuchen sagen muss, und die bisherigen Ersuchen."""
    with closing(open_store(path)) as db:
        root = identity.canonical(db, customer_id)
        measures.require_open(db, root)
        blocked, _ = _Case(db, root, "erasure", None).blockers()
        decided = journal.of_customer(db, PROCESS, identity.members(db, root))
        return {"immediate": not blocked, "grounds": [{"id": key, "label": label} for key, label in RESTRICTION_GROUNDS.items()],
                "requests": [{"kind": item["inputs"]["request"], "outcome": item["outcome"], "recorded_at": item["recorded_at"]} for item in reversed(decided)]}


def _open_texts(case, held):
    """Legt zurückgehaltene Texte einer Person vor, aber dieselbe Auswahl nur einmal. Liefert Prüfwert und Kennung eines neuen Anliegens."""
    places = sorted([name, column, key] for name, _, column, key in held)
    digest = hashlib.sha256(json.dumps(places).encode()).hexdigest()
    earlier = journal.of_customer(case.db, PROCESS, identity.members(case.db, case.root))
    if any(item["inputs"].get("texts") == digest for item in earlier):
        return digest, None
    return digest, conversation_store.open_in(
        case.db, case.root, "general", "Datenauskunft: Texte in Prüfung",
        f"Meine Datenauskunft enthält {len(held)} Texte noch nicht, weil sie andere Personen nennen können. Bitte prüfen Sie diese und geben Sie mir den Rest.",
        case.actor, case.recorded)


def disclose_own_data(customer_id, actor, path=None):
    """Vollständige Kopie mit allen Pflichtangaben. Nur einzelne Texte von Mitarbeitenden warten auf eine Person."""
    def action(case):
        if case.held:
            conversation_id = case.refer("Datenauskunft", "Ich bitte um eine Auskunft über alle zu mir gespeicherten Daten.", "Die Regel ist angehalten.", {})
            case.request("referred", {})
            return {"outcome": "referred", "conversation_id": conversation_id}
        held, usernames = [], auth.customer_usernames(identity.members(case.db, case.root))
        who, tables = inventory.disclose(case.db, case.root, usernames, held)
        inputs, conversation_id = {"tables": len(tables), "held": len(held)}, None
        if held:
            inputs["texts"], conversation_id = _open_texts(case, held)
        outcome = "partly" if held else "provided"
        case.request(outcome, {"held": len(held)} if held else {})
        case.decide(outcome, f"Auskunft erteilt, {len(held)} Texte in Prüfung." if held else "Vollständige Auskunft erteilt.", inputs)
        fields = {}
        for _, label, _, _ in held:
            fields[label] = fields.get(label, 0) + 1
        return {"outcome": outcome, "conversation_id": conversation_id, "disclosure": {
            "created_at": case.recorded, "customer_ids": list(who.customers), "information": {"version": information.VERSION, "sections": information.sections()},
            "in_review": [{"label": label, "texts": count} for label, count in fields.items()],
            "notes": ["Die IBAN ist maskiert.", "Angaben zu anderen Personen und zu Beschäftigten sind nicht enthalten.",
                      "Ihre hochgeladenen Dateien öffnen Sie im Portal beim jeweiligen Schaden oder Anliegen."],
            "tables": tables}}
    result = _write(customer_id, "disclosure", actor, path, action)
    if "disclosure" in result:
        ids = result["disclosure"]["customer_ids"]
        result["disclosure"] |= {"accounts": auth.customer_accounts(ids), "experiments": experiment_store.disclose(ids)}
    return result


def _with_reason(text, reason):
    return f"{text} {reason}" if reason else text


def request_own_erasure(customer_id, actor, reason=None, path=None):
    """Ohne laufende Vorgänge sofort angenommen und bestätigt. Sonst entscheidet eine Person, weil dann Pflichten oder Ansprüche entgegenstehen können."""
    reason = text_input(reason, "Die Begründung")

    def action(case):
        blocked, erasable_from = case.blockers()
        if blocked:
            conversation_id = case.refer("Löschung meiner Daten", _with_reason("Ich verlange die Löschung meiner Daten.", reason), "Eine Person entscheidet: " + ", ".join(blocked) + ".", {"blocked": blocked})
            case.request("referred", {}, reason or FROM_PORTAL)
            return {"outcome": "referred", "conversation_id": conversation_id}
        case.request("restricted", {"erasable_from": erasable_from}, reason or FROM_PORTAL)
        measures.place(case.db, case.root, "restriction", "Löschersuchen", case.actor, case.recorded)
        letter = customer_letters.erasure_accepted(case.db, erasable_from, settlement.recipient(case.db, case.root), case.recorded)
        case.decide("restricted", "Löschersuchen angenommen, bis zur Löschung eingeschränkt.", {"erasable_from": erasable_from})
        return {"outcome": "restricted", "erasable_from": erasable_from, "letter": letter}
    return _write(customer_id, "erasure", actor, path, action)


def request_own_restriction(customer_id, ground, actor, reason=None, path=None):
    """Ohne laufende Vorgänge sofort eingeschränkt und bestätigt. Einen laufenden Vertrag kann die App nicht einschränken, das regelt eine Person."""
    if not isinstance(ground, str) or ground not in RESTRICTION_GROUNDS:
        raise ValueError("Bitte wählen Sie einen Grund aus.")
    reason = text_input(reason, "Die Begründung")

    def action(case):
        blocked, _ = case.blockers()
        if blocked:
            conversation_id = case.refer("Einschränkung der Verarbeitung", _with_reason(f"Ich verlange, die Verarbeitung meiner Daten einzuschränken. Grund: {RESTRICTION_GROUNDS[ground]}.", reason),
                                         "Eine Person entscheidet: " + ", ".join(blocked) + ".", {"ground": ground, "blocked": blocked})
            return {"outcome": "referred", "conversation_id": conversation_id}
        measures.place(case.db, case.root, "restriction", _with_reason(f"{FROM_PORTAL}: {RESTRICTION_GROUNDS[ground]}.", reason), case.actor, case.recorded)
        letter = customer_letters.restriction_placed(case.db, settlement.recipient(case.db, case.root), case.recorded)
        case.decide("restricted", "Verarbeitung auf Verlangen eingeschränkt.", {"ground": ground})
        return {"outcome": "restricted", "letter": letter}
    return _write(customer_id, "restriction", actor, path, action)
