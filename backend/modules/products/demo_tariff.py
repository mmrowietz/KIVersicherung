"""Ausschließlich fiktiver Tarif für die Entwicklung der Antragsstrecke."""

from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP
from dataclasses import replace

from .change_pricing import ChangePricingRules
from .termination_terms import TerminationTerms
from .termination_reasons import ProductReasonCatalog
from .line_reasons import PRIVATE_LIABILITY_REASONS
from .line_events import PRIVATE_LIABILITY_EVENTS
from .line_claims import (PRIVATE_LIABILITY_CLAIM_KINDS, PRIVATE_LIABILITY_DETAILED_KINDS, PRIVATE_LIABILITY_DETAILED_RESERVES,
                          PRIVATE_LIABILITY_RESERVES)
from .line_coverages import PRIVATE_LIABILITY_COVERAGES, PRIVATE_LIABILITY_EXCLUSIONS
from .line_taxes import PRIVATE_LIABILITY_TAX
from .claim_reserves import ReserveRules
from .claim_rules import ClaimRules
from .business_events import ProductEventCatalog
from .payment_plan import PaymentPlanRules
from .renewal import RenewalRules
from .offer_rules import OfferRules
from .tariff_change import TariffChangeRules
from .premium_adjustment import PremiumAdjustmentRules
from .underwriting import AcceptanceRules, DecisionRule
from .models import Coverage, FactorTable, PremiumModel, PremiumTerm, Product, ProductVersion


def table(name, values):
    return FactorTable(name, tuple((key, D(value)) for key, value in values))


LEGACY_DEMO_VERSION = ProductVersion(
    Product("phv-demo", "Privathaftpflicht", "Privathaftpflicht Demo"),
    "demo-1", date(2026, 1, 1),
    (Coverage("private-liability", "Private Haftpflicht", "Fiktiver Leistungsumfang für die Demo.", D("10000000")),),
    PremiumModel(
        PremiumTerm(D("38"), (
            table("postal_group", [(str(i), str(D("1") + D(i) / 100)) for i in range(10)]),
            table("age_band", [("18-29", "1.2"), ("30-59", "1"), ("60-100", "0.95")]),
            table("family", [("Single", "1"), ("Couple", "1.45")]),
            table("children", [(i, str(D("1") + D(i) * D("0.12"))) for i in range(11)]),
        )),
        PremiumTerm(D("12"), (
            table("family", [("Single", "1"), ("Couple", "1.1")]),
            table("children", [(i, str(D("1") + D(i) * D("0.02"))) for i in range(11)]),
        )),
        "EUR", "year",
    ),
    AcceptanceRules(
        "phv-legacy-limits-v1", "privathaftpflicht", 1,
        (
            DecisionRule("adult", "age", "gte", 18, "accepted", "Die Demo-Altersregel ist erfüllt."),
        ),
        "rejected", "Keine Annahmeregel ist erfüllt.",
    ),
    change_pricing_rules=ChangePricingRules("phv-change-demo-v6",
                                           ("family", "children", "postal_code", "birth_date", "holder", "renewal", "tariff",
                                            "adjustment"),
                                           ("street", "house_number", "city")),
    termination_terms=TerminationTerms("phv-termination-demo-v3", 14, 14, 30),
    termination_reasons=ProductReasonCatalog(
        "phv-demo", "phv-demo-gruende-v1", PRIVATE_LIABILITY_REASONS,
        ("customer_request", "replacement_contract", "duplicate_contract"),
        ("customer_request", "duplicate_application"),
    ),
    business_events=ProductEventCatalog(
        "phv-demo", "phv-demo-vorfaelle-v27", PRIVATE_LIABILITY_EVENTS,
        ("contract_issue", "application_withdrawal", "cancellation_withdrawal", "payment_default_cure", "address_change", "household_change",
         "customer_cancellation", "customer_after_claim", "payment_default", "first_premium_rescission", "insurer_ordinary", "insurer_after_claim",
         "disclosure_rescission", "disclosure_contest", "disclosure_termination", "risk_increase_termination", "disclosure_adjustment", "customer_after_disclosure",
         "risk_lapsed", "double_insurance", "policyholder_death",
         "policyholder_death_continuation", "policyholder_death_retraction",
         "birth_date_correction", "payment_frequency_change", "mandate_grant", "mandate_revocation",
         "policyholder_change", "tariff_change", "premium_adjustment", "premium_adjustment_reversal", "special_cancellation", "contract_renewal",
         "claim_report", "claim_item_report", "claim_reassignment", "claim_review", "claim_decision",
         "claim_advance_request", "claim_advance_decision", "claim_payment_proposal", "claim_payment_approval", "claim_repayment", "claim_reclaim_waiver",
         "claim_payment_rejection", "claim_supplement", "claim_note", "claim_defence",
         "claim_dialogue_answer", "claim_dialogue_completion", "claim_coverage_assignment", "claim_demand"),
    ),
    payment_plan_rules=PaymentPlanRules("phv-payment-demo-v1", (("yearly", D("0")), ("quarterly", D("0")), ("monthly", D("0")))),
    renewal_rules=RenewalRules("phv-renewal-demo-v2"),
    tariff_change_rules=TariffChangeRules("phv-tariff-change-demo-v2", ("demo-2", "demo-3", "demo-4")),
    adjustment_rules=PremiumAdjustmentRules("phv-adjustment-demo-v2", D("20")),
    claim_rules=ClaimRules("phv-claims-demo-v1", PRIVATE_LIABILITY_CLAIM_KINDS),
    reserve_rules=ReserveRules("phv-reserve-demo-v1", PRIVATE_LIABILITY_RESERVES),
    tax_rules=PRIVATE_LIABILITY_TAX,
    offer_rules=OfferRules("phv-offer-demo-v1", valid_days=30),
)

DEMO_VERSION = replace(
    LEGACY_DEMO_VERSION, version="demo-2",
    acceptance_rules=AcceptanceRules(
        "phv-acceptance-demo-v2", "privathaftpflicht", 1,
        (
            DecisionRule("age-limit", "age", "gte", 90, "rejected", "Das fiktive Demo-Höchstalter ist erreicht."),
            DecisionRule("adult", "age", "gte", 18, "accepted", "Die Demo-Altersregel ist erfüllt."),
        ),
        "rejected", "Keine Annahmeregel ist erfüllt.",
    ),
    change_pricing_rules=ChangePricingRules("phv-change-demo-v6",
                                           ("family", "children", "postal_code", "birth_date", "holder", "renewal", "tariff",
                                            "adjustment"),
                                           ("street", "house_number", "city")),
    tariff_change_rules=TariffChangeRules("phv-tariff-change-demo-v2", ("demo-3", "demo-4")),
)

EXTENDED_DEMO_VERSION = replace(
    DEMO_VERSION, version="demo-3",
    contents=(
        Coverage("private-liability", "Private Haftpflicht", "Fiktiver Leistungsumfang für die Demo.", D("20000000")),
        Coverage("key-loss", "Schlüsselverlust", "Fiktive Zusatzleistung für die Demo.", D("50000")),
    ),
    premium_model=replace(
        DEMO_VERSION.premium_model,
        damage_cost=replace(DEMO_VERSION.premium_model.damage_cost, base=D("52")),
        fixed_cost=replace(DEMO_VERSION.premium_model.fixed_cost, base=D("14")),
    ),
    tariff_change_rules=TariffChangeRules("phv-tariff-change-demo-v2", ("demo-2", "demo-4")),
)

DETAILED_DEMO_VERSION = replace(
    EXTENDED_DEMO_VERSION, version="demo-4",
    contents=PRIVATE_LIABILITY_COVERAGES, general_exclusions=PRIVATE_LIABILITY_EXCLUSIONS,
    premium_model=replace(
        DEMO_VERSION.premium_model,
        damage_cost=replace(DEMO_VERSION.premium_model.damage_cost, base=D("60")),
        fixed_cost=replace(DEMO_VERSION.premium_model.fixed_cost, base=D("14")),
    ),
    claim_rules=ClaimRules("phv-claims-demo-v2", PRIVATE_LIABILITY_DETAILED_KINDS),
    reserve_rules=ReserveRules("phv-reserve-demo-v2", PRIVATE_LIABILITY_DETAILED_RESERVES),
    tariff_change_rules=TariffChangeRules("phv-tariff-change-demo-v2", ("demo-2", "demo-3")),
)


def calculate_demo(inputs, version=DEMO_VERSION):
    if not isinstance(inputs, dict):
        raise ValueError("Ein Eingabeobjekt wird benötigt.")
    postal = inputs.get("postal_code")
    age = inputs.get("age")
    family = inputs.get("family")
    children = inputs.get("children")
    if not isinstance(postal, str) or len(postal) != 5 or not postal.isascii() or not postal.isdigit():
        raise ValueError("Die Demo erwartet eine fünfstellige Postleitzahl.")
    if type(age) is not int or not 18 <= age <= 100:
        raise ValueError("Das Demo-Alter muss zwischen 18 und 100 liegen.")
    if family not in ("Single", "Couple") or type(children) is not int or not 0 <= children <= 10:
        raise ValueError("Familienstand oder Kinderzahl ist ungültig.")
    # Für die Demo gilt bei Paaren das Alter der zuerst erfassten Person.
    factors = {"postal_group": postal[0], "age_band": "18-29" if age < 30 else "30-59" if age < 60 else "60-100",
               "family": family, "children": children}
    model = version.premium_model
    damage = model.damage_cost.calculate(factors)
    fixed = model.fixed_cost.calculate(factors)
    rounded = lambda value: str(value.quantize(D("0.01"), rounding=ROUND_HALF_UP))
    return {"product": version.product.id, "version": version.version, "currency": model.currency,
            "period": model.period, "damage_cost": str(damage), "fixed_cost": str(fixed),
            "premium": rounded(damage + fixed), "example": True}
