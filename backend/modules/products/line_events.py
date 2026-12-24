"""Geschäftsvorfälle je Sparte. Alle Fristen und Folgen sind fiktive Demoregeln."""
from .business_events import BusinessEvent, LineEventCatalog

_INSURER_CANCELLATION = ("end_contract", "insurer_cancellation_letter", "settle_premium")

PRIVATE_LIABILITY_EVENTS = LineEventCatalog(
    "privathaftpflicht", "phv-vorfaelle-v4", (
        BusinessEvent("customer_cancellation", "Kündigung durch den Kunden", "customer",
                      ("end_contract", "confirm_cancellation", "settle_premium")),
        BusinessEvent("payment_default", "Kündigung wegen Zahlungsverzugs", "insurer", _INSURER_CANCELLATION,
                      notice_days=0, preconditions=("completed_dunning",)),
        BusinessEvent("insurer_ordinary", "Ordentliche Kündigung durch den Versicherer", "insurer",
                      _INSURER_CANCELLATION, effective_rule="insurance_year_end", notice_days=90),
        # Entwurf. Folgen und Fristen werden mit Schritt 8 des Umsetzungsplans festgelegt.
        BusinessEvent("policyholder_death", "Tod des Versicherungsnehmers", "third_party",
                      ("end_contract", "settle_premium", "pause_dunning", "lock_portal_access"),
                      state="planned", effective_rule="event_date"),
        BusinessEvent("birth_date_correction", "Berichtigung des Geburtsdatums", "insurer",
                      ("reprice_birth_date", "endorsement_letters", "settle_premium"),
                      effective_rule="contract_start", category="change"),
        BusinessEvent("payment_frequency_change", "Änderung der Zahlweise", "customer",
                      ("agree_payment_frequency", "payment_frequency_letter"),
                      effective_rule="next_period", category="change"),
        BusinessEvent("mandate_grant", "Erteilung oder Wechsel des Lastschriftmandats", "customer",
                      ("store_mandate", "mandate_letter"), effective_rule="event_date", category="change"),
        BusinessEvent("mandate_revocation", "Widerruf des Lastschriftmandats", "customer",
                      ("end_mandate", "mandate_revocation_letter"), effective_rule="event_date", category="change"),
        BusinessEvent("policyholder_change", "Wechsel des Versicherungsnehmers", "customer",
                      ("transfer_contract", "holder_change_letters", "settle_premium"),
                      effective_rule="after_withdrawal_period", category="change"),
    ),
)
