"""Geschäftsvorfälle je Sparte. Alle Fristen und Folgen sind fiktive Demoregeln."""
from .business_events import BusinessEvent, LineEventCatalog

_DEATH = ("settle_premium", "pause_dunning", "suspend_mandate", "lock_portal_access", "death_letter")
_INSURER_CANCELLATION = ("end_contract", "insurer_cancellation_letter", "settle_premium")

PRIVATE_LIABILITY_EVENTS = LineEventCatalog(
    "privathaftpflicht", "phv-vorfaelle-v7", (
        BusinessEvent("customer_cancellation", "Kündigung durch den Kunden", "customer",
                      ("end_contract", "confirm_cancellation", "settle_premium")),
        BusinessEvent("payment_default", "Kündigung wegen Zahlungsverzugs", "insurer", _INSURER_CANCELLATION,
                      notice_days=0, preconditions=("completed_dunning",)),
        BusinessEvent("insurer_ordinary", "Ordentliche Kündigung durch den Versicherer", "insurer",
                      _INSURER_CANCELLATION, effective_rule="insurance_year_end", notice_days=90),
        BusinessEvent("policyholder_death", "Tod des Versicherungsnehmers", "third_party",
                      ("end_contract", *_DEATH), effective_rule="day_after_event"),
        BusinessEvent("policyholder_death_continuation", "Fortführung nach Tod des Versicherungsnehmers", "third_party",
                      ("transfer_contract", "holder_change_letters", *_DEATH), effective_rule="report_day", category="change"),
        BusinessEvent("policyholder_death_retraction", "Rücknahme einer Todesfallmeldung", "insurer",
                      ("restore_contract", "endorsement_letters", "settle_premium", "death_retraction_letters"),
                      effective_rule="reverted_event", category="change"),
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
        BusinessEvent("tariff_change", "Tarifwechsel", "customer",
                      ("change_tariff", "endorsement_letters", "settle_premium"),
                      effective_rule="from_today", category="change"),
        BusinessEvent("contract_renewal", "Verlängerung eines befristeten Vertrags", "insurer",
                      ("renew_contract", "renewal_letter", "bill_renewal"), effective_rule="term_end", notice_days=30,
                      category="term"),
        BusinessEvent("contract_expiry", "Auslaufen nach abgelehnter Verlängerung", "insurer", ("expiry_letter",),
                      effective_rule="term_end", notice_days=30, category="term"),
    ),
)
