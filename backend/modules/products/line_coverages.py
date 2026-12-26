"""Gegliederte Leistungen der Privathaftpflicht mit Text, Deckungsmerkmalen und Ausschlüssen. Alle Texte und Beträge sind fiktiv."""
from decimal import Decimal as D

from .coverage_features import Condition, Exclusion
from .models import Coverage


def _is(feature, *values):
    return Condition(feature, values)


_WHERE = _is("place", "germany", "europe", "world")
_ORDINARY = (_is("activity", "private"), _is("causer", "insured"), _is("claimant", "third_party"), _WHERE)

PRIVATE_LIABILITY_COVERAGES = (
    Coverage("property-damage", "Sachschäden", "Sie beschädigen im Alltag eine fremde Sache.", D("20000000"), terms=(
        "Wir ersetzen Schäden an fremden Sachen, für die Sie als Privatperson nach dem Gesetz haften.",
        "Wir prüfen, ob Sie haften, und wehren unberechtigte Forderungen ab.",
    ), requires=(_is("damage_type", "property"), _is("object", "third_party"), *_ORDINARY), part_of="private-liability"),
    Coverage("personal-injury", "Personenschäden", "Durch Ihr Verhalten wird ein Mensch verletzt oder getötet.", D("20000000"), terms=(
        "Wir ersetzen Schäden durch Verletzung oder Tod eines Menschen, für die Sie als Privatperson nach dem Gesetz haften.",
        "Dazu gehören Behandlungskosten, Verdienstausfall und Schmerzensgeld.",
    ), requires=(_is("damage_type", "injury"), *_ORDINARY), part_of="private-liability"),
    Coverage("financial-loss", "Vermögensschäden", "Jemand hat einen finanziellen Nachteil, ohne dass eine Sache oder ein Mensch zu Schaden kommt.", D("20000000"), terms=(
        "Wir ersetzen reine Vermögensschäden, für die Sie als Privatperson nach dem Gesetz haften.",
    ), requires=(_is("damage_type", "financial"), *_ORDINARY), part_of="private-liability"),
    Coverage("rental-damage", "Schäden an gemieteten Räumen", "Sie beschädigen Ihre Mietwohnung oder ein Ferienzimmer.", D("5000000"), terms=(
        "Wir ersetzen Schäden an Räumen, die Sie zu privaten Zwecken gemietet haben, einschließlich fest eingebauter Teile.",
    ), requires=(_is("damage_type", "property"), _is("object", "rented_room"), *_ORDINARY), exclusions=(
        Exclusion("rental-wear", "Abnutzung und Verschleiß.", (_is("wear", "yes"),)),)),
    Coverage("borrowed-items", "Schäden an geliehenen Sachen", "Sie beschädigen etwas, das Sie geliehen oder gemietet haben.", D("50000"), terms=(
        "Wir ersetzen Schäden an beweglichen Sachen, die Sie privat geliehen oder gemietet haben.",
    ), requires=(_is("damage_type", "property"), _is("object", "borrowed"), *_ORDINARY), exclusions=(
        Exclusion("borrowed-wear", "Abnutzung und Verschleiß.", (_is("wear", "yes"),)),), deductible=D("150")),
    Coverage("favours", "Schäden bei Gefälligkeiten", "Sie helfen unentgeltlich, etwa bei einem Umzug, und beschädigen dabei etwas.", D("100000"), terms=(
        "Wir ersetzen Sachschäden, die Sie bei unentgeltlicher Hilfe verursachen, auch wenn Sie nach dem Gesetz nicht haften.",
    ), requires=(_is("damage_type", "property"), _is("object", "third_party"), _is("activity", "favour"), _is("causer", "insured"),
                 _is("claimant", "third_party"), _WHERE)),
    Coverage("key-loss", "Verlust privater Schlüssel", "Sie verlieren einen fremden Schlüssel, der Ihnen privat überlassen wurde.", D("50000"), terms=(
        "Wir ersetzen die Kosten für neue Schlüssel und den nötigen Austausch von Schlössern oder Schließanlagen, wenn Sie einen fremden privaten Schlüssel verlieren.",
    ), requires=(_is("damage_type", "loss"), _is("object", "private_key"), *_ORDINARY)),
    Coverage("work-key-loss", "Verlust beruflicher Schlüssel", "Sie verlieren einen Schlüssel, den Ihnen Ihr Arbeitgeber überlassen hat.", D("50000"), terms=(
        "Wir ersetzen die Kosten für neue Schlüssel und den nötigen Austausch von Schlössern oder Schließanlagen, wenn Sie einen beruflich überlassenen Schlüssel verlieren.",
    ), requires=(_is("damage_type", "loss"), _is("object", "work_key"), _is("activity", "professional"), _is("causer", "insured"),
                 _is("claimant", "third_party"), _WHERE), deductible=D("150")),
    Coverage("young-children", "Schäden durch kleine Kinder", "Ihr Kind ist zu jung, um selbst zu haften, und beschädigt etwas.", D("100000"), terms=(
        "Wir ersetzen Sachschäden durch mitversicherte Kinder, die wegen ihres Alters nicht haften, auch wenn Sie Ihre Aufsichtspflicht erfüllt haben.",
    ), requires=(_is("damage_type", "property"), _is("object", "third_party"), _is("activity", "private"), _is("causer", "young_child"),
                 _is("claimant", "third_party"), _WHERE)),
    Coverage("bad-debt", "Forderungsausfall", "Jemand schädigt Sie und kann nicht zahlen.", D("20000000"), terms=(
        "Wir ersetzen Ihren eigenen Schaden, wenn der Verursacher nach einem rechtskräftigen Urteil nicht zahlen kann und die Vollstreckung erfolglos war.",
    ), requires=(_is("damage_type", "property", "injury"), _is("activity", "private"), _is("causer", "other"), _is("claimant", "insured"),
                 _is("enforceable_title", "yes"), _WHERE)),
)

PRIVATE_LIABILITY_EXCLUSIONS = (
    Exclusion("intent", "Schäden, die eine versicherte Person vorsätzlich verursacht.", (_is("intent", "yes"), _is("causer", "insured"))),
    Exclusion("professional", "Schäden aus Beruf, Gewerbe oder Amt. Der Verlust beruflicher Schlüssel bleibt versichert.",
              (_is("activity", "professional"),), ("work-key-loss",)),
    Exclusion("vehicle", "Schäden durch den Gebrauch von Fahrzeugen, für die eine eigene Haftpflichtversicherung vorgeschrieben ist.", (_is("vehicle", "yes"),)),
    Exclusion("household", "Ansprüche von Personen, die mit Ihnen im selben Haushalt leben oder mitversichert sind.", (_is("claimant", "household"),)),
)
