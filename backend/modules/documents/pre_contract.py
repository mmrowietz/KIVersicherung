"""Unterlagen zum Vertrag: Produktinformationsblatt, Bedingungen, Vertragsinformationen und Widerrufsbelehrung.

Alle Angaben folgen aus der Produktversion. Was die Demo nicht festlegt, steht ausdrücklich als offen im Text.
"""
from decimal import Decimal

from ..products.payment_plan import FREQUENCIES

RULESET = "pre-contract-demo-v1"
INSURER = "KI Versicherung (Demo), Beispielstraße 1, 12345 Demostadt"
LABELS = {"yearly": "jährlich", "quarterly": "vierteljährlich", "monthly": "monatlich"}


def benefits(quote):
    lines = [f"- {item['title']}: {item['description']}" + (f" (bis {item['limit']} {quote['currency']})" if item.get("limit") else "")
             for item in quote.get("contents", [])]
    return lines or ["- siehe Produktbeschreibung"]


def instruction(days, early_agreed):
    """Widerrufsbelehrung. ``early_agreed``: Der Schutz beginnt mit Zustimmung vor dem Ende der Frist, ``None`` vor dem Antrag."""
    kept = {True: "Sie haben zugestimmt, dass Ihr Versicherungsschutz vor dem Ende der Widerrufsfrist beginnt. Den Beitrag für die Zeit "
                  "bis zum Ende des Tages, an dem Ihr Widerruf eingeht, behalten wir deshalb. Leistungen für einen Schaden behalten Sie.",
            False: "Haben Sie Leistungen für einen Schaden erhalten, behalten Sie diese. Wir behalten dann den Beitrag für die Zeit bis zu "
                   "Ihrem Widerruf, höchstens den Wert der Leistungen.",
            None: "Beginnt Ihr Versicherungsschutz mit Ihrer Zustimmung vor dem Ende der Widerrufsfrist, erstatten wir nur den Beitrag für die "
                  "Zeit nach dem Eingang Ihres Widerrufs. Leistungen für einen Schaden behalten Sie."}[early_agreed]
    return [f"Sie können Ihre Vertragserklärung innerhalb von {days} Tagen ohne Begründung widerrufen. Die Frist beginnt, wenn Ihnen der "
            "Versicherungsschein mit Bedingungen, Vertragsinformationen und dieser Belehrung zugegangen ist. Rechtzeitiges Absenden genügt.",
            f"So widerrufen Sie: auf unserer öffentlichen Seite unter „Vertrag widerrufen“, im Kundenportal oder in Textform an {INSURER}.",
            "Folgen: Ihr Versicherungsschutz endet. Zu erstattende Beiträge zahlen wir innerhalb von 30 Tagen zurück. " + kept,
            "Widerrufen Sie nicht, bleibt der Vertrag bestehen."]


def _payment(quote, frequency, product):
    surcharge = product.payment_plan_rules.surcharge(frequency)
    return (f"Der Jahresbeitrag beträgt {quote['premium']} {quote['currency']} einschließlich Versicherungsteuer. Sie zahlen {LABELS[frequency]}"
            + (f" in {FREQUENCIES[frequency]} Raten" if FREQUENCIES[frequency] > 1 else "")
            + (f" mit {surcharge} % Zuschlag" if surcharge else " ohne Zuschlag") + ".")


def _cancellation(product):
    ordinary = product.business_events.resolve("customer_cancellation", "customer")
    return (f"Sie können mit einer Frist von {product.termination_terms.cancellation_notice_days} Tagen kündigen"
            + (", zum Ende eines Versicherungsjahres." if ordinary.effective_rule == "insurance_year_end" else ", zu jedem späteren Tag."))


def _term(start, end, product):
    if not end:
        return f"Der Versicherungsschutz beginnt am {start}, frühestens mit dem Abschluss des Vertrags. Der Vertrag läuft unbefristet."
    years = product.renewal_rules and product.renewal_rules.years
    return (f"Der Versicherungsschutz beginnt am {start}, frühestens mit dem Abschluss des Vertrags, und läuft bis zum {end} (ausschließlich). "
            + (f"Danach verlängert sich der Vertrag um jeweils {years} Jahr{'e' if years > 1 else ''}, sofern er nicht gekündigt wird."
               if years else "Danach endet er."))


def terms(product, quote, start, end, frequency):
    """Produktinformationsblatt, Bedingungen und Vertragsinformationen. Gleicher Wortlaut vor dem Antrag und im Versicherungsschein."""
    covered = {item["id"] for item in (content.describe() for content in product.contents)}
    kinds = product.claim_rules.kinds if product.claim_rules else ()
    insured = [kind.label for kind in kinds if kind.coverage_id in covered]
    excluded = [kind.label for kind in kinds if kind.coverage_id not in covered]
    claim_right = product.termination_terms.claim_cancellation_months
    return [
        "1. Produktinformationsblatt", f"Produkt: {product.product.name} ({quote['product']}), Tarif {quote['version']}",
        "Was ist versichert?", *benefits(quote),
        *(["Schadenarten: " + ", ".join(insured)] if insured else []),
        "Was ist nicht versichert?", *([f"- {label}" for label in excluded] or ["- In der Demo sind keine weiteren Ausschlüsse festgelegt."]),
        "Was muss ich beachten?", "Machen Sie im Antrag richtige Angaben, zahlen Sie den Beitrag rechtzeitig und melden Sie Schäden unverzüglich.",
        "", "2. Versicherungsbedingungen (Demo)",
        "Beitrag: " + _payment(quote, frequency, product),
        "Laufzeit: " + _term(start, end, product),
        "Kündigung: " + _cancellation(product),
        *([f"Nach einem Schaden können Sie innerhalb von {claim_right} Monat{'en' if claim_right > 1 else ''} nach unserer Entscheidung kündigen."]
          if claim_right else []),
        "Zahlungsverzug: Bleibt ein Folgebeitrag trotz Mahnung mit Frist offen, kann der Versicherungsschutz entfallen und der Vertrag gekündigt werden.",
        "", "3. Vertragsinformationen",
        f"Versicherer: {INSURER}. Hauptgeschäft ist die Schadenversicherung. Er ist erfunden und steht in keinem Handelsregister.",
        "Zustandekommen: Sie stellen den Antrag. Der Vertrag entsteht, sobald wir ihn nach unseren Annahmeregeln angenommen und den "
        "Versicherungsschein erstellt haben.",
        "Gültigkeit: Diese Angaben gelten für den genannten Beginn und Beitrag, solange der Tarif angeboten wird.",
        "Weitere Kosten entstehen nicht. Es gilt deutsches Recht, die Vertragssprache ist Deutsch.",
        "Beschwerden: Bei Entscheidungen, die eine Regel automatisch trifft, können Sie die Prüfung durch einen Menschen verlangen. "
        "Aufsichtsbehörde und Schlichtungsstelle sind für die Demo nicht festgelegt.",
        "Datenschutz: Wir verarbeiten Ihre Angaben, um Antrag und Vertrag zu bearbeiten."]


def information(product, quote, start, end, frequency, withdrawal_until, early, notice):
    """Vollständiger Text vor dem Antrag, ohne Angaben zur Person."""
    return "\n".join([
        f"Unterlagen zu Ihrem Antrag: {product.product.name}, Tarif {quote['version']}", "",
        *terms(product, quote, start, end, frequency),
        "", "4. Widerrufsbelehrung", *instruction(product.termination_terms.application_withdrawal_days, None),
        *([f"Ihr gewünschter Beginn am {start} liegt voraussichtlich vor dem Ende der Widerrufsfrist am {withdrawal_until}. "
           "Dafür benötigen wir Ihre ausdrückliche Zustimmung."] if early else []),
        "", notice]) + "\n"
