"""Bedingungen einer Produktversion als Text. Gleicher Wortlaut auf der Produktseite, vor dem Antrag und zum Vertrag."""


def _amount(value, currency):
    return f"{value:,.0f} {currency}".replace(",", ".") if value == value.to_integral_value() else f"{value:,.2f} {currency}".translate({44: ".", 46: ","})


def _cancellation(product):
    ordinary = product.business_events.resolve("customer_cancellation", "customer")
    return (f"Sie können mit einer Frist von {product.termination_terms.cancellation_notice_days} Tagen kündigen"
            + (", zum Ende eines Versicherungsjahres." if ordinary.effective_rule == "insurance_year_end" else ", zu jedem späteren Tag."))


def general(product):
    """Regeln für jeden Vertrag dieser Version, ohne Angaben aus dem Antrag."""
    claim_right = product.termination_terms.claim_cancellation_months
    return ["Kündigung: " + _cancellation(product),
            *([f"Nach einem Schaden können Sie innerhalb von {claim_right} Monat{'en' if claim_right > 1 else ''} nach unserer Entscheidung kündigen."]
              if claim_right else []),
            "Zahlungsverzug: Bleibt ein Folgebeitrag trotz Mahnung mit Frist offen, kann der Versicherungsschutz entfallen und der Vertrag gekündigt werden."]


def exclusions(product):
    return [item.text for item in product.general_exclusions or ()]


def _coverage(item, currency):
    return {"id": item.id, "title": item.title, "paragraphs": [
        *(item.terms or (item.description,)),
        *(f"Nicht versichert: {exclusion.text}" for exclusion in item.exclusions),
        "Höchstleistung je Schaden: " + (_amount(item.limit, currency) if item.limit is not None else "ohne Höchstbetrag") + ".",
        *([f"Selbstbeteiligung je Schaden: {_amount(item.deductible, currency)}."] if item.deductible else [])]}


def coverages(product):
    return [_coverage(item, product.premium_model.currency) for item in product.contents]


def benefit_lines(product):
    """Leistungsbedingungen für die Unterlagen. Leer bei Versionen ohne gegliederte Leistungen."""
    if product.general_exclusions is None:
        return []
    lines = []
    for number, section in enumerate(coverages(product), 1):
        lines += [f"Leistung {number}: {section['title']}", *(f"- {text}" for text in section["paragraphs"])]
    return [*lines, "Für alle Leistungen nicht versichert:", *(f"- {text}" for text in exclusions(product))]


def describe(product):
    return {"product": product.product.name, "version": product.version, "coverages": coverages(product),
            "exclusions": exclusions(product), "general": general(product)}
