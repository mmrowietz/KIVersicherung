"""Ausschließlich fiktiver Tarif für die Entwicklung der Antragsstrecke."""

from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP

from .models import Coverage, FactorTable, PremiumModel, PremiumTerm, Product, ProductVersion


def table(name, values):
    return FactorTable(name, tuple((key, D(value)) for key, value in values))


DEMO_VERSION = ProductVersion(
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
)


def calculate_demo(inputs):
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
    model = DEMO_VERSION.premium_model
    damage = model.damage_cost.calculate(factors)
    fixed = model.fixed_cost.calculate(factors)
    rounded = lambda value: str(value.quantize(D("0.01"), rounding=ROUND_HALF_UP))
    return {"product": DEMO_VERSION.product.id, "version": DEMO_VERSION.version, "currency": model.currency,
            "period": model.period, "damage_cost": str(damage), "fixed_cost": str(fixed),
            "premium": rounded(damage + fixed), "example": True}
