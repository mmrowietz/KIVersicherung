"""Geschlüsselte Änderungen. Jede Bewegung eines Vertrags nennt genau eine davon als Anlass.

Die Datenbank führt dieselbe Liste in ``change_types``. Eine neue Änderung braucht deshalb auch eine Migration.
"""
from dataclasses import dataclass

CATEGORIES = {"start": "Beginn", "change": "Änderung", "term": "Laufzeit", "termination": "Beendigung", "reversal": "Rücknahme",
              "unknown": "Unbekannt"}
# Folgen im Vorgangskatalog, die neue Zeitscheiben eines Vertrags erzeugen.
MOVING_CONSEQUENCES = {"end_contract", "transfer_contract", "reprice_birth_date", "change_tariff", "adjust_premium",
                       "renew_contract", "restore_contract", "issue_contract", "revoke_contract", "withdraw_cancellation",
                       "change_address", "change_household", "reverse_adjustment", "adjust_disclosed_risk"}


@dataclass(frozen=True)
class ChangeType:
    code: str
    label: str
    category: str


CHANGE_TYPES = tuple(ChangeType(*values) for values in (
    ("contract_issue", "Vertragsbeginn", "start"),
    ("household_change", "Änderung von Familienstand oder Kindern", "change"),
    ("address_change", "Umzug", "change"),
    ("birth_date_correction", "Berichtigung des Geburtsdatums", "change"),
    ("policyholder_change", "Wechsel des Versicherungsnehmers", "change"),
    ("policyholder_death_continuation", "Fortführung nach Tod des Versicherungsnehmers", "change"),
    ("tariff_change", "Tarifwechsel", "change"),
    ("premium_adjustment", "Beitragsanpassung im Bestand", "change"),
    ("contract_renewal", "Verlängerung eines befristeten Vertrags", "term"),
    ("customer_cancellation", "Kündigung durch den Kunden", "termination"),
    ("special_cancellation", "Sonderkündigung nach Beitragserhöhung", "termination"),
    ("payment_default", "Kündigung wegen Zahlungsverzugs", "termination"),
    ("insurer_ordinary", "Ordentliche Kündigung durch den Versicherer", "termination"),
    ("insurer_after_claim", "Kündigung durch den Versicherer nach einem Schaden", "termination"),
    ("policyholder_death", "Tod des Versicherungsnehmers", "termination"),
    ("application_withdrawal", "Widerruf des Antrags", "termination"),
    ("cancellation_withdrawal", "Rücknahme einer Kündigung", "reversal"),
    ("policyholder_death_retraction", "Rücknahme einer Todesfallmeldung", "reversal"),
    ("legacy_change", "Änderung ohne überlieferten Anlass", "unknown"),
    ("payment_default_cure", "Unwirksame Kündigung nach Zahlung", "reversal"),
    ("customer_after_claim", "Kündigung durch den Kunden nach einem Schaden", "termination"),
    ("premium_adjustment_reversal", "Rücknahme einer Beitragsanpassung", "reversal"),
    ("first_premium_rescission", "Rücktritt wegen nicht gezahlten Erstbeitrags", "termination"),
    ("disclosure_rescission", "Rücktritt wegen falscher Angaben", "termination"),
    ("disclosure_contest", "Anfechtung wegen arglistiger Täuschung", "termination"),
    ("disclosure_termination", "Kündigung wegen falscher Angaben", "termination"),
    ("risk_increase_termination", "Kündigung wegen Gefahrerhöhung", "termination"),
    ("customer_after_disclosure", "Kündigung durch den Kunden nach einer Vertragsanpassung", "termination"),
    ("risk_lapsed", "Wegfall des versicherten Risikos", "termination"),
    ("double_insurance", "Aufhebung wegen Mehrfachversicherung", "termination"),
    ("disclosure_adjustment", "Vertragsanpassung nach falscher Angabe oder Gefahrerhöhung", "change"),
))
LABELS = {item.code: item.label for item in CHANGE_TYPES}
# Erklärungen des Versicherers zu falschen Angaben und Gefahrerhöhung, nur aus einem Fall mit Anhörung (modules/disclosure).
DISCLOSURE = ("disclosure_rescission", "disclosure_contest", "disclosure_termination", "risk_increase_termination")
INSURER_TERMINATIONS = ("payment_default", "first_premium_rescission", "insurer_ordinary", "insurer_after_claim", *DISCLOSURE)
# Anlass einer Vertragsänderung, wenn der Vorgang keinen anderen nennt.
BY_KIND = {"family": "household_change", "address": "address_change", "birth_date": "birth_date_correction",
           "holder": "policyholder_change", "tariff": "tariff_change", "adjustment": "premium_adjustment",
           "renewal": "contract_renewal"}
