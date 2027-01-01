"""Wortlaut der Schreiben zu falschen Angaben und Gefahrerhöhung. Vor einem echten Betrieb rechtlich zu prüfen."""
from . import rules
from ..documents import remedies

_FAMILY = {"Single": "Single", "Couple": "Paar"}


def value_text(field, value):
    return "nicht gespeichert" if value is None else _FAMILY.get(value, value) if field == "family" else str(value)


def circumstances(case):
    """Umstände, auf die sich die Erklärung stützt (§ 21 Abs. 1 Satz 3 VVG)."""
    before = "Im Antrag" if case["kind"] == rules.STATEMENT else "In Ihrem Vertrag"
    return [*(f"{rules.FIELDS[field]}: {before} steht „{value_text(field, case['stated'][field])}“. Nach unserer Kenntnis richtig ist „{value_text(field, value)}“."
              for field, value in case["actual"].items()),
            *([f"Das gilt seit dem {case['occurred_on']}."] if case["kind"] == rules.INCREASE else []),
            f"Davon wissen wir seit dem {case['known_on']}, aus: {case['evidence']}"]


def _premium(finding):
    return ("Mit der richtigen Angabe hätten wir den Vertrag nach unseren Annahmeregeln nicht geschlossen." if not finding.insurable else
            f"Mit der richtigen Angabe beträgt der Jahresbeitrag {finding.premium_after} statt {finding.premium_before} {finding.currency}.")


def hearing(case, answer_until):
    statement = case["kind"] == rules.STATEMENT
    return ("Ihre Angaben im Antrag: Bitte nehmen Sie Stellung" if statement else "Änderung Ihres Risikos: Bitte nehmen Sie Stellung", [
        "Wir haben Hinweise, dass " + ("eine Angabe in Ihrem Antrag nicht stimmt." if statement else "sich Ihr Risiko erhöht hat, ohne dass wir davon wussten."),
        *circumstances(case), _premium(case["finding"]), "",
        "Entschieden ist noch nichts. Bevor eine Person entscheidet, möchten wir Ihre Sicht kennen:",
        "- Stimmt unsere Feststellung?", "- Wie kam es dazu?" if statement else "- Seit wann ist das so, und warum haben wir es nicht erfahren?",
        f"Antworten Sie bitte bis zum {answer_until}, im Kundenportal unter „Meine Policen“ oder mit einem Schreiben an uns. "
        "Danach entscheiden wir mit den Angaben, die uns vorliegen.", "",
        "Mögliche Folgen: " + ("Ihr Beitrag kann steigen, auch rückwirkend. Wir können den Vertrag kündigen, von ihm zurücktreten oder ihn bei arglistiger Täuschung anfechten."
                               if statement else "Ihr Beitrag kann ab der Änderung steigen. Statt dessen können wir den Vertrag kündigen."),
        "Was davon in Frage kommt, hängt auch davon ab, ob und wie stark Sie die Abweichung zu vertreten haben."])


_TITLES = {rules.ADJUST: "Anpassung Ihres Vertrags ", rules.NOTICE: "Kündigung durch den Versicherer ", rules.NOW: "Kündigung durch den Versicherer ",
           rules.RESCIND: "Rücktritt vom Vertrag ", rules.CONTEST: "Anfechtung des Vertrags "}


def decision(case, chosen, answers, *, day, effective=None, premiums=None, terminable_until=None):
    """Erklärung an den Kunden. ``day`` ist der erste Tag ohne Vertrag, ``effective`` der Beginn einer Anpassung mit ``premiums`` heute vorher und nachher."""
    measure, currency = chosen["measure"], case["finding"].currency
    effect = {
        rules.ADJUST: lambda: [
            f"Wir passen Ihren Vertrag ab dem {effective} an die richtige Angabe an. Der Jahresbeitrag steigt von {premiums[0]} auf {premiums[1]} {currency}.",
            "Einen Unterschied für vergangene Zeit berechnen wir mit einer eigenen Rechnung.",
            *([f"Ihr Kündigungsrecht: Der Beitrag steigt um mehr als 10 Prozent. Sie können den Vertrag deshalb bis zum {terminable_until} ohne Frist kündigen, "
               "im Kundenportal unter „Meine Policen“ oder mit einem Schreiben an uns."] if terminable_until else [])],
        rules.NOTICE: lambda: [f"Wir kündigen den Vertrag zum {day}. Ab diesem Tag besteht kein Versicherungsschutz mehr."],
        rules.NOW: lambda: [f"Wir kündigen den Vertrag ohne Frist. Ab dem {day} besteht kein Versicherungsschutz mehr."],
        rules.RESCIND: lambda: [f"Wir treten vom Vertrag zurück. Der Rücktritt wirkt mit Zugang dieses Schreibens, wir rechnen mit dem {day}.",
                                "Den Beitrag bis dahin behalten wir (§ 39 Abs. 1 VVG).",
                                "Für frühere Schäden leisten wir nur, wenn die falsche Angabe weder für den Schaden noch für unsere Leistungspflicht ursächlich war (§ 21 Abs. 2 VVG)."],
        rules.CONTEST: lambda: [f"Wir fechten unsere Vertragserklärung wegen arglistiger Täuschung an. Die Anfechtung wirkt mit Zugang dieses Schreibens, wir rechnen mit dem {day}.",
                                "Den Beitrag bis dahin behalten wir (§ 39 Abs. 1 VVG). Der Vertrag gilt als von Anfang an nichtig, Leistungen für Schäden stehen Ihnen nicht zu."],
    }[measure]()
    return _TITLES[measure] + case["policy_id"], [
        *effect, "", "Wir stützen uns auf diese Umstände:", *circumstances(case), _premium(case["finding"]), "",
        f"Rechtsgrundlage: {chosen['basis']}",
        f"Bewertung: {rules.FAULTS[chosen['fault']]}. {chosen['reason']}",
        "Ihre Stellungnahme haben wir berücksichtigt." if answers else "Eine Stellungnahme von Ihnen lag uns nicht vor.",
        *remedies.notice()]


def waived():
    return "Ihre Angaben: Es bleibt alles, wie es ist", [
        "Wir hatten Sie um eine Stellungnahme gebeten. Die Prüfung ist beendet.", "Ihr Vertrag läuft unverändert weiter. Sie müssen nichts tun."]

