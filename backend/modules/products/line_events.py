"""Geschäftsvorfälle je Sparte. Alle Fristen und Folgen sind fiktive Demoregeln."""
from .business_events import DELIVERY_DAYS, BusinessEvent, LineEventCatalog
from .states import Transition

_DEATH = ("settle_premium", "pause_dunning", "suspend_mandate", "lock_portal_access", "death_letter")
_INSURER_CANCELLATION = ("end_contract", "insurer_cancellation_letter", "settle_premium")

# Zustandsübergänge. Ob ein Übergang im Einzelfall möglich ist, entscheiden zusätzlich Fristen und Voraussetzungen.
_RUNNING = ("active", "expiring", "cancelled_customer")
_CONTRACT = (*_RUNNING, "cancelled_insurer", "ended_death")
_BY_CUSTOMER = (Transition("contract", ("active", "expiring"), "cancelled_customer"),
                Transition("contract", ("cancelled_customer",), "cancelled_customer", "Neues Datum ersetzt das bisherige Vertragsende"))
# Über eine Verlängerung wird 30 Tage vor dem Ende entschieden. Vorgänge mit längerer Vorfrist kommen danach zu spät.
_BY_INSURER = (Transition("contract", ("active",), "cancelled_insurer"),
               Transition("contract", ("cancelled_customer",), "cancelled_insurer", "Vertrag läuft am neuen Vertragsende noch"))
_UNTIL_END = Transition("contract", _CONTRACT[:4], None, "Vertrag läuft am Wirksamkeitstag noch")
_RESTRICTIONS = (Transition("mandate", ("active",), "suspended"), Transition("dunning", ("enabled",), "paused"),
                 Transition("portal_access", ("open",), "locked"))
_INTERVALS = {"yearly": "Jährliche", "quarterly": "Vierteljährliche", "monthly": "Monatliche"}
_BEFORE_REPORT = {"active": "lief", "expiring": "lief aus", "cancelled_customer": "war vom Kunden gekündigt",
                  "cancelled_insurer": "war vom Versicherer gekündigt"}


def _frequencies(condition):
    """Wechsel von jeder Zahlweise in jede andere."""
    return tuple(Transition("payment_frequency", tuple(f for f in _INTERVALS if f != target), target, condition.format(label))
                 for target, label in _INTERVALS.items())


_DECIDABLE = ("in_review", "payable", "reclaim", "closed")
_NEW_PERSON = Transition("customer_record", ("none",), "active", "Neue Person wird als Kunde angelegt")
_DECEASED = Transition("customer_record", ("active",), "deceased", "Die Meldung gilt auch für Kunden ohne Vertrag")

TRANSITIONS = {
    "contract_issue": (Transition("application", ("accepted",), "issued"), Transition("contract", ("none",), "active"),
                       *(Transition("payment_frequency", ("none",), state, f"{label} Zahlweise beantragt")
                         for state, label in _INTERVALS.items()),
                       Transition("invoice", ("none",), "open", "Erstes Versicherungsjahr")),
    "application_withdrawal": (Transition("application", ("unassigned", "identity_review", "accepted", "start_confirmation", "issued"), "revoked"),
                               Transition("contract", _CONTRACT, "revoked", "Zum Antrag besteht bereits ein Vertrag"),
                               Transition("refund", ("none",), "ordered", "Guthaben und gültiges Mandat"),
                               Transition("refund", ("none",), "account_missing", "Guthaben ohne bekanntes Konto")),
    "cancellation_withdrawal": (
        Transition("contract", ("cancelled_customer", "cancelled_insurer"), "active", "Verlängerung war nicht abgelehnt"),
        Transition("contract", ("cancelled_customer", "cancelled_insurer"), "expiring", "Verlängerung war zuvor abgelehnt"),
        Transition("contract", ("cancelled_insurer",), "cancelled_customer", "Kunde hatte zuvor selbst gekündigt")),
    "payment_default_cure": (
        Transition("contract", ("cancelled_insurer",), "active", "Verlängerung war nicht abgelehnt"),
        Transition("contract", ("cancelled_insurer",), "expiring", "Verlängerung war zuvor abgelehnt"),
        Transition("contract", ("cancelled_insurer",), "cancelled_customer", "Kunde hatte zuvor selbst gekündigt")),
    "address_change": (Transition("contract", _CONTRACT, None, "Vertrag gehört in dieser Zeit dem umgezogenen Kunden"),),
    "household_change": (_UNTIL_END,),
    "customer_cancellation": _BY_CUSTOMER,
    "special_cancellation": _BY_CUSTOMER,
    "customer_after_claim": _BY_CUSTOMER,
    "payment_default": (*_BY_INSURER, Transition("contract", ("expiring",), "cancelled_insurer"),
                        Transition("termination_proposal", ("open",), "approved")),
    "insurer_ordinary": _BY_INSURER,
    "insurer_after_claim": _BY_INSURER,
    "policyholder_death": (
        Transition("contract", _CONTRACT[:4], "ended_death", "Vertrag läuft nach dem Todestag noch"),
        Transition("contract", _CONTRACT, None, "Vertrag ist für den Kunden schon beendet oder übertragen"), *_RESTRICTIONS,
        _DECEASED),
    "policyholder_death_continuation": (Transition("contract", ("active", "expiring"), "active", "Eine andere Person führt den Vertrag fort"),
                                        *_RESTRICTIONS, _DECEASED, _NEW_PERSON),
    "policyholder_death_retraction": (
        *(Transition("contract", ("ended_death",), state, f"Vertrag {before} vor der Meldung")
          for state, before in _BEFORE_REPORT.items()),
        Transition("contract", _CONTRACT[:4], "active", "Fortführung und ihre Kündigungen werden aufgehoben, Verlängerung war nicht abgelehnt"),
        Transition("contract", ("active",), "expiring", "Fortführung wird aufgehoben, Verlängerung war zuvor abgelehnt"),
        *_frequencies("{} Zahlweise galt vor der Fortführung"),
        Transition("mandate", ("suspended",), "active"),
        Transition("mandate", ("active",), "ended", "Mandat der Person, die den Vertrag fortgeführt hat"),
        Transition("dunning", ("paused",), "enabled"), Transition("portal_access", ("locked",), "open"),
        Transition("customer_record", ("deceased",), "active")),
    "birth_date_correction": (Transition("contract", _CONTRACT, None, "Beitrag wird für die Zeit dieses Kunden neu berechnet"),),
    "payment_frequency_change": _frequencies("{} Zahlweise gewählt"),
    "mandate_grant": (Transition("mandate", ("none", "ended"), "active"),
                      Transition("mandate", ("active",), "active", "Neue Bankverbindung ersetzt das bisherige Mandat")),
    "mandate_revocation": (Transition("mandate", ("active",), "ended"),),
    "policyholder_change": (Transition("contract", ("active", "expiring"), "active", "Neuer Versicherungsnehmer übernimmt den Vertrag"),
                            Transition("mandate", ("active",), "ended", "Mandat des bisherigen Versicherungsnehmers"),
                            _NEW_PERSON),
    "tariff_change": (_UNTIL_END,),
    "premium_adjustment": (Transition("contract", ("active", "cancelled_customer", "cancelled_insurer"), None,
                                      "Vertrag läuft am Anpassungstag noch"),),
    "contract_renewal": (Transition("contract", ("active",), "active", "Neue Laufzeit"),
                         Transition("invoice", ("none",), "open", "Erstes Jahr der neuen Laufzeit")),
    "contract_expiry": (Transition("contract", ("active",), "expiring", "Annahmeregeln oder Tarif lassen keine Verlängerung zu"),),
    "premium_adjustment_reversal": (Transition("contract", _CONTRACT, None, "Ausgleich für die Zeit ab dem Anpassungstag"),),
    "claim_report": (Transition("claim_item", ("none",), "reported"),),
    "claim_item_report": (Transition("claim_item", ("none",), "reported", "Schaden ist noch nicht in Prüfung"),
                          Transition("claim_item", ("none",), "in_review", "Schaden ist bereits in Prüfung")),
    "claim_reassignment": (Transition("claim_item", ("reported", "in_review"), None),
                           Transition("claim_item", ("payable", "reclaim", "closed"), "in_review", "Bisherige Entscheidung entfällt"),
                           Transition("claim_payment", ("pending",), "outdated")),
    "claim_review": (Transition("claim_item", ("reported",), "in_review"),
                     Transition("claim_item", _DECIDABLE, None, "Andere Person übernimmt oder neue Angaben werden bestätigt")),
    "claim_decision": (Transition("claim_item", _DECIDABLE, "payable", "Leistung über dem gezahlten Betrag"),
                       Transition("claim_item", _DECIDABLE, "closed", "Ablehnung, Schließung oder Betrag schon gezahlt"),
                       Transition("claim_item", _DECIDABLE, "reclaim", "Leistung unter dem gezahlten Betrag"),
                       Transition("claim_payment", ("pending",), "outdated")),
    "claim_payment_proposal": (Transition("claim_item", ("payable",), None), Transition("claim_payment", ("none",), "pending")),
    "claim_payment_approval": (Transition("claim_item", ("payable",), "closed"), Transition("claim_payment", ("pending",), "approved")),
    "claim_repayment": (Transition("claim_item", ("reclaim",), "closed", "Rückforderung vollständig beglichen"),
                        Transition("claim_item", ("reclaim",), "reclaim", "Teilbetrag beglichen")),
    "claim_reclaim_waiver": (Transition("claim_item", ("reclaim",), "closed", "Verzicht auf den Rest"),
                             Transition("claim_item", ("reclaim",), "reclaim", "Verzicht auf einen Teil")),
    "claim_payment_rejection": (Transition("claim_item", ("payable",), None), Transition("claim_payment", ("pending",), "rejected")),
    "claim_supplement": (Transition("claim_item", ("reported", *_DECIDABLE), None, "Neue Angaben sind vor der nächsten Entscheidung zu bestätigen"),),
    "claim_dialogue_answer": (Transition("claim_item", ("reported", "in_review"), None),),
    "claim_dialogue_completion": (Transition("claim_item", ("reported", "in_review"), None, "Neue Angaben sind vor der Entscheidung zu bestätigen"),),
    "claim_coverage_assignment": (Transition("claim_item", ("in_review",), None),
                                  Transition("claim_item", ("payable", "reclaim", "closed"), "in_review", "Bisherige Entscheidung entfällt"),
                                  Transition("claim_payment", ("pending",), "outdated")),
    "claim_note": (Transition("claim_item", ("reported", *_DECIDABLE), None),),
    "claim_defence": (Transition("proceeding", ("none",), "running"),
                      Transition("claim_item", ("reported", *_DECIDABLE), None, "Die Klage ändert die Entscheidung nicht, der Schaden bleibt aber offen")),
}


def _event(code, *values, **options):
    return BusinessEvent(code, *values, transitions=TRANSITIONS[code], **options)


PRIVATE_LIABILITY_EVENTS = LineEventCatalog(
    "privathaftpflicht", "phv-vorfaelle-v22", (
        _event("contract_issue", "Vertragsbeginn", "insurer",
               ("issue_contract", "agree_payment_frequency", "policy_letter", "first_invoice", "invite_to_portal"), effective_rule="agreed_start",
               preconditions=("accepted_application",), category="application"),
        _event("application_withdrawal", "Widerruf des Antrags", "customer",
               ("revoke_application", "revoke_contract", "settle_premium", "order_refund", "withdrawal_letters"), effective_rule="withdrawal",
               preconditions=("withdrawal_period",), category="application", legal_basis="§§ 8, 9 VVG; § 356a BGB"),
        _event("cancellation_withdrawal", "Rücknahme einer Kündigung", "customer",
               ("withdraw_cancellation", "reinstatement_letter", "endorsement_letters", "settle_premium"),
               effective_rule="reverted_event", preconditions=("own_cancellation",), category="change", legal_basis="§ 130 BGB"),
        _event("payment_default_cure", "Unwirksame Kündigung nach Zahlung", "customer",
               ("withdraw_cancellation", "cure_letter", "endorsement_letters", "settle_premium"),
               effective_rule="reverted_event", preconditions=("cure_payment",), category="change", legal_basis="§ 38 VVG"),
        _event("address_change", "Umzug", "customer", ("change_address", "endorsement_letters", "settle_premium"),
               effective_rule="customer_move", category="change"),
        _event("household_change", "Änderung von Familienstand oder Kindern", "customer",
               ("change_household", "endorsement_letters", "settle_premium"), effective_rule="chosen_day", category="change"),
        _event("customer_cancellation", "Kündigung durch den Kunden", "customer",
               ("end_contract", "confirm_cancellation", "settle_premium"), legal_basis="§§ 11, 18 VVG"),
        _event("customer_after_claim", "Kündigung durch den Kunden nach einem Schaden", "customer",
               ("end_contract", "confirm_cancellation", "settle_premium"), effective_rule="after_claim_decision",
               preconditions=("recent_claim_decision",), legal_basis="§§ 92, 111 VVG"),
        _event("payment_default", "Kündigung wegen Zahlungsverzugs", "insurer",
               ("end_contract", "insurer_cancellation_letter", "offer_cure", "settle_premium"), notice_days=0,
               delivery_days=DELIVERY_DAYS, preconditions=("completed_dunning",), legal_basis="§§ 37, 38 VVG"),
        _event("insurer_ordinary", "Ordentliche Kündigung durch den Versicherer", "insurer",
               _INSURER_CANCELLATION, effective_rule="insurance_year_end", notice_days=90, notice_months=3,
               delivery_days=DELIVERY_DAYS, legal_basis="§§ 11, 18 VVG"),
        _event("insurer_after_claim", "Kündigung durch den Versicherer nach einem Schaden", "insurer",
               _INSURER_CANCELLATION, notice_days=30, notice_months=1, delivery_days=DELIVERY_DAYS,
               preconditions=("recent_claim_benefit",), legal_basis="§§ 92, 111 VVG"),
        _event("policyholder_death", "Tod des Versicherungsnehmers", "third_party",
               ("end_contract", *_DEATH), effective_rule="day_after_event", legal_basis="§ 80 VVG"),
        _event("policyholder_death_continuation", "Fortführung nach Tod des Versicherungsnehmers", "third_party",
               ("transfer_contract", "holder_change_letters", *_DEATH), effective_rule="report_day", category="change"),
        _event("policyholder_death_retraction", "Rücknahme einer Todesfallmeldung", "insurer",
               ("restore_contract", "endorsement_letters", "settle_premium", "death_retraction_letters"),
               effective_rule="reverted_event", category="change"),
        _event("birth_date_correction", "Berichtigung des Geburtsdatums", "insurer",
               ("reprice_birth_date", "endorsement_letters", "settle_premium"),
               effective_rule="contract_start", category="change"),
        _event("payment_frequency_change", "Änderung der Zahlweise", "customer",
               ("agree_payment_frequency", "payment_frequency_letter"),
               effective_rule="next_period", category="change"),
        _event("mandate_grant", "Erteilung oder Wechsel des Lastschriftmandats", "customer",
               ("store_mandate", "mandate_letter"), effective_rule="event_date", category="change"),
        _event("mandate_revocation", "Widerruf des Lastschriftmandats", "customer",
               ("end_mandate", "mandate_revocation_letter"), effective_rule="event_date", category="change"),
        _event("policyholder_change", "Wechsel des Versicherungsnehmers", "customer",
               ("transfer_contract", "holder_change_letters", "settle_premium"),
               effective_rule="after_withdrawal_period", category="change"),
        _event("tariff_change", "Tarifwechsel", "customer",
               ("change_tariff", "endorsement_letters", "settle_premium"),
               effective_rule="from_today", category="change"),
        _event("premium_adjustment", "Beitragsanpassung im Bestand", "insurer",
               ("adjust_premium", "adjustment_letter", "settle_premium"), effective_rule="adjustment_day",
               preconditions=("second_person_approval",), category="change"),
        _event("premium_adjustment_reversal", "Rücknahme einer Beitragsanpassung", "insurer",
               ("reverse_adjustment", "endorsement_letters", "settle_premium"), effective_rule="reverted_event",
               preconditions=("granted_dispute",), category="change"),
        _event("special_cancellation", "Sonderkündigung nach Beitragserhöhung", "customer",
               ("end_contract", "confirm_cancellation", "settle_premium"), effective_rule="announced_adjustment",
               preconditions=("premium_increase",), legal_basis="§ 40 VVG"),
        _event("contract_renewal", "Verlängerung eines befristeten Vertrags", "insurer",
               ("renew_contract", "renewal_letter", "bill_renewal"), effective_rule="term_end", notice_days=30,
               category="term"),
        _event("contract_expiry", "Auslaufen nach abgelehnter Verlängerung", "insurer", ("expiry_letter",),
               effective_rule="term_end", notice_days=30, category="term", legal_basis="§ 11 VVG"),
        _event("claim_report", "Schadenmeldung", "customer",
               ("open_claim", "assign_claim_contract", "assess_claim_items", "update_claim_reserves", "claim_receipt"), effective_rule="event_date", category="claim"),
        _event("claim_item_report", "Nachmeldung eines Teilschadens", "customer",
               ("add_claim_item", "assess_claim_items", "update_claim_reserves", "claim_item_receipt"), effective_rule="event_date", category="claim"),
        _event("claim_reassignment", "Änderung der Vertragszuordnung eines Schadens", "insurer",
               ("assign_claim_contract", "assess_claim_items", "update_claim_reserves", "claim_assignment_letter"), effective_rule="event_date", category="claim"),
        _event("claim_review", "Prüfung eines Schadens", "insurer", ("start_claim_review", "update_claim_reserves"),
               effective_rule="processing_day", category="claim"),
        _event("claim_decision", "Entscheidung über Teilschäden", "insurer", ("decide_claim_items", "update_claim_reserves", "claim_decision_letter"),
               effective_rule="processing_day", preconditions=("current_claim_cover",), category="claim"),
        _event("claim_payment_proposal", "Vorschlag einer Schadenzahlung", "insurer", ("propose_claim_payment",),
               effective_rule="processing_day", preconditions=("payable_claim_decision",), category="claim"),
        _event("claim_payment_approval", "Freigabe einer Schadenzahlung", "insurer",
               ("pay_claim_item", "update_claim_reserves", "claim_payment_letter"), effective_rule="processing_day",
               preconditions=("payable_claim_decision", "second_person_approval"), category="claim"),
        _event("claim_repayment", "Rückzahlung zu einem Schaden", "insurer", ("book_claim_repayment", "update_claim_reserves"),
               effective_rule="processing_day", preconditions=("open_claim_reclaim",), category="claim"),
        _event("claim_reclaim_waiver", "Verzicht auf eine Rückforderung zu einem Schaden", "insurer", ("waive_claim_reclaim", "update_claim_reserves"),
               effective_rule="processing_day", preconditions=("open_claim_reclaim", "recovery_result"), category="claim"),
        _event("claim_payment_rejection", "Ablehnung einer Schadenzahlung", "insurer", ("reject_claim_payment",),
               effective_rule="processing_day", category="claim"),
        _event("claim_supplement", "Ergänzung zu einem Schaden", "customer", ("add_claim_statement",),
               effective_rule="processing_day", category="claim"),
        _event("claim_dialogue_answer", "Antwort im Schadendialog", "customer", ("add_dialogue_entry",),
               effective_rule="processing_day", preconditions=("open_claim_dialogue",), category="claim"),
        _event("claim_dialogue_completion", "Abschluss des Schadendialogs", "customer",
               ("add_dialogue_entry", "assess_claim_items", "update_claim_reserves", "claim_coverage_letter"), effective_rule="event_date",
               preconditions=("open_claim_dialogue",), category="claim"),
        _event("claim_coverage_assignment", "Zuordnung zu Leistungen durch eine Person", "insurer",
               ("confirm_claim_coverage", "update_claim_reserves", "claim_coverage_letter"), effective_rule="event_date", category="claim"),
        _event("claim_note", "Interne Notiz zu einem Schaden", "insurer", ("add_claim_note",),
               effective_rule="processing_day", category="claim"),
        _event("claim_defence", "Klage gegen den Kunden zu einem Schaden", "third_party",
               ("open_claim_defence", "update_claim_reserves", "claim_defence_letter"), effective_rule="processing_day",
               preconditions=("insured_claim_items",), category="claim"),
    ),
)
