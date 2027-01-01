"""Unterlagen zum Vertrag: Produktinformationsblatt, Bedingungen, Vertragsinformationen und Widerrufsbelehrung.

Alle Angaben folgen aus der Produktversion. Was die Demo nicht festlegt, steht ausdrücklich als offen im Text.
"""
from decimal import Decimal

from ..products import conditions
from ..products.payment_plan import FREQUENCIES

RULESET = "pre-contract-demo-v2"  # v2: gesonderter Hinweis auf die Folgen falscher Angaben
INSURER = "KI Versicherung (Demo), Beispielstraße 1, 12345 Demostadt"
LABELS = {"yearly": "jährlich", "quarterly": "vierteljährlich", "monthly": "monatlich"}


def _deductible(item, quote):
    return f", Selbstbeteiligung {item['deductible']} {quote['currency']}" if item.get("deductible") else ""


def benefits(quote):
    lines = [f"- {item['title']}: {item['description']}" + (f" (bis {item['limit']} {quote['currency']}{_deductible(item, quote)})" if item.get("limit") else "")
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


def duty_notice():
    """Gesonderte Mitteilung über die Folgen falscher Angaben (§ 19 Abs. 5 VVG). Ohne sie hat der Versicherer die Rechte daraus nicht."""
    return ["WICHTIGER HINWEIS: Folgen falscher Angaben (§ 19 Abs. 5 VVG)",
            "Wir fragen Sie im Antrag nach Geburtsdatum, Familienstand, Kinderzahl und Anschrift. Beantworten Sie diese Fragen bitte richtig und vollständig. "
            "Ist eine Angabe falsch, können diese Folgen eintreten:",
            "- Rücktritt: Bei Vorsatz oder grober Fahrlässigkeit können wir vom Vertrag zurücktreten. Dann besteht kein Schutz mehr. Für frühere Schäden leisten wir nur, "
            "wenn die falsche Angabe dafür nicht ursächlich war.",
            "- Kündigung: Bei einfacher Fahrlässigkeit oder ohne Ihr Verschulden können wir mit einer Frist von einem Monat kündigen.",
            "- Anpassung: Hätten wir den Vertrag auch mit der richtigen Angabe geschlossen, nur zu einem anderen Beitrag, treten wir nur bei Vorsatz zurück. Sonst gilt dieser Beitrag "
            "auf unser Verlangen ab Beginn, ohne Ihr Verschulden ab dem laufenden Versicherungsjahr. Steigt er um mehr als 10 Prozent, können Sie innerhalb eines Monats "
            "nach Zugang unserer Mitteilung ohne Frist kündigen.",
            "Diese Rechte müssen wir innerhalb eines Monats schriftlich geltend machen, nachdem wir von der falschen Angabe erfahren haben. Sie erlöschen fünf Jahre nach "
            "Vertragsschluss, bei Vorsatz oder Arglist nach zehn Jahren. Täuschen Sie uns arglistig, können wir den Vertrag auch anfechten."]


def _payment(quote, frequency, product):
    surcharge = product.payment_plan_rules.surcharge(frequency)
    return (f"Der Jahresbeitrag beträgt {quote['premium']} {quote['currency']} einschließlich Versicherungsteuer. Sie zahlen {LABELS[frequency]}"
            + (f" in {FREQUENCIES[frequency]} Raten" if FREQUENCIES[frequency] > 1 else "")
            + (f" mit {surcharge} % Zuschlag" if surcharge else " ohne Zuschlag") + ".")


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
    excluded = [*conditions.exclusions(product), *(kind.label for kind in kinds if kind.coverage_id not in covered)]
    return [
        "1. Produktinformationsblatt", f"Produkt: {product.product.name} ({quote['product']}), Tarif {quote['version']}",
        "Was ist versichert?", *benefits(quote),
        *(["Schadenarten: " + ", ".join(insured)] if insured else []),
        "Was ist nicht versichert?", *([f"- {label}" for label in excluded] or ["- In der Demo sind keine weiteren Ausschlüsse festgelegt."]),
        "Was muss ich beachten?", "Machen Sie im Antrag richtige Angaben, zahlen Sie den Beitrag rechtzeitig und melden Sie Schäden unverzüglich.",
        "", "2. Versicherungsbedingungen (Demo)",
        "Beitrag: " + _payment(quote, frequency, product),
        "Laufzeit: " + _term(start, end, product),
        *conditions.general(product),
        *conditions.benefit_lines(product),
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
        *duty_notice(), "",
        *terms(product, quote, start, end, frequency),
        "", "4. Widerrufsbelehrung", *instruction(product.termination_terms.application_withdrawal_days, None),
        *([f"Ihr gewünschter Beginn am {start} liegt voraussichtlich vor dem Ende der Widerrufsfrist am {withdrawal_until}. "
           "Dafür benötigen wir Ihre ausdrückliche Zustimmung."] if early else []),
        "", notice]) + "\n"
