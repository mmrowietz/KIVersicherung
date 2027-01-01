"""Zentrale Definition von Geschäftsvorfällen und ihren Folgen.

Die Sparte definiert Vorfälle, das Produkt wählt daraus aus und kann einzelne Definitionen ersetzen.
Hier stehen nur Regeln. Die Ausführung der Folgen liegt in ``backend/database/consequences.py``.
"""
from dataclasses import dataclass
from datetime import timedelta

from ..policies.periods import months_later
from .states import Transition, paths

INITIATORS = ("customer", "insurer", "third_party")
CATEGORIES = ("application", "termination", "change", "term", "claim")  # application: Antrag und Abschluss, term: Ablauf einer Laufzeit
STATES = ("implemented", "planned")
RECENT_CLAIM_DAYS = 30  # So lange nach der Entscheidung darf eine Kündigung nach Schaden zugehen, höchstens einen Monat
DELIVERY_DAYS = 4  # Angenommene Zeit bis zum Zugang eines Schreibens
EFFECTIVE_RULES = {
    "any_day": "Jeder Tag ab Ende der Vorfrist",
    "insurance_year_end": "Nur zum Ende eines Versicherungsjahres",
    "event_date": "Tag des Ereignisses",
    "day_after_event": "Mit Ablauf des Ereignistags",
    "report_day": "Ab dem Tag der Meldung",
    "reverted_event": "Rückwirkend zum Wirksamkeitsdatum des zurückgenommenen Vorgangs",
    "next_period": "Ab dem nächsten noch nicht berechneten Versicherungsjahr",
    "after_withdrawal_period": "Ab heute, nach Versicherungsbeginn und Ablauf der Widerrufsfrist",
    "from_today": "Ab heute, während der Vertrag läuft",
    "term_end": "Zum vereinbarten Vertragsende",
    "processing_day": "Am Tag der Bearbeitung",
    "adjustment_day": "Beginn des ersten Versicherungsjahres ab dem Stichtag",
    "announced_adjustment": "Zum mitgeteilten Tag der Beitragserhöhung, solange die Frist ab der Mitteilung läuft",
    "after_claim_decision": "Frühestens am Tag nach dem Eingang, spätestens zum Ende des laufenden Versicherungsjahres",
    "disclosure_receipt": "Mit dem angenommenen Zugang des Schreibens, bei einer Kündigung mit Frist einen Monat danach",
    "disclosed_risk": "Ab Versicherungsbeginn oder ab der Gefahrerhöhung, ohne Verschulden bei Angaben im Antrag ab dem laufenden Versicherungsjahr",
    "after_report": "Mit Ablauf des Tages, an dem die Erklärung eingeht, frühestens am genannten Tag",
    "contract_start": "Rückwirkend ab Versicherungsbeginn",
    "withdrawal": "Rückwirkend ab Versicherungsbeginn. Nach Zustimmung zum Beginn vor Fristende oder einem gemeldeten Schaden mit Ablauf des Tages, an dem der Widerruf eingeht",
    "agreed_start": "Zum beantragten Versicherungsbeginn",
    "chosen_day": "Ab dem gewählten Tag, während der Vertrag läuft",
    "customer_move": "Ab dem Tag des Umzugs, solange der Kunde Versicherungsnehmer ist",
}
PRECONDITIONS = {
    "completed_dunning": "Abgeschlossenes Mahnverfahren mit offenem Folgebeitrag, ohne Mahnsperre und ohne offenen Einspruch",
    "completed_first_premium_dunning": "Abgeschlossenes Mahnverfahren mit offenem Erstbeitrag, ohne Mahnsperre und ohne offenen Einspruch. "
                                       "Zu keinem versicherten Schaden steht die Entscheidung aus oder wurde geleistet",
    "second_person_approval": "Freigabe durch eine zweite Person",
    "second_person_or_small_claim_rule": "Freigabe durch eine zweite Person. Bei einer Zusage der Regel für kleine Schäden gelten stattdessen ihre festen Grenzen",
    "current_claim_cover": "In Prüfung, mit unveränderter Deckung. Leistung nur mit Versicherungsschutz und innerhalb der Grenze",
    "recent_claim_benefit": f"Entschiedene Leistung an den heutigen Versicherungsnehmer in den letzten {RECENT_CLAIM_DAYS} Tagen, höchstens einem Monat, vor Zugang der Kündigung",
    "open_claim_dialogue": "Der Teilschaden ist versichert und noch nicht entschieden, der Tarif beschreibt seine Leistungen mit Merkmalen",
    "insured_claim_items": "Alle betroffenen Teilschäden sind mit unveränderter Deckung versichert, die Akte ist nicht gelöscht",
    "assigned_property_damage": "Alle Teilschäden sind Sachschäden, versichert, nach dem Schadendialog eindeutig zugeordnet und nicht entschieden",
    "payable_claim_decision": "Geltende Entscheidung oder geltender Abschlag mit offenem Betrag und unveränderter Deckung",
    "open_claim_reclaim": "Neu entschiedener Teilschaden, für den mehr gezahlt als entschieden ist",
    "claim_month_elapsed": "Ein Monat seit der Anzeige eines versicherten, noch nicht entschiedenen Teilschadens ist vorbei, kein Abschlag ist bereits verlangt",
    "open_advance_request": "Offenes Verlangen des Kunden, Schaden in Prüfung durch die entscheidende Person",
    "recovery_result": "Wirksames Ergebnis einer eigenen Klage über diese Rückforderung",
    "granted_dispute": "Einspruch gegen die Anpassung mit Abhilfe entschieden",
    "premium_increase": "Mitgeteilte Beitragsanpassung mit höherem Beitrag",
    "heard_disclosure": "Fall mit angehörtem Kunden und gewahrter Frist. Eine Person hat das Verschulden bewertet, die Regel lässt diese Folge zu",
    "disclosure_increase": "Vertragsanpassung nach falscher Angabe oder Gefahrerhöhung, die den Beitrag um mehr als 10 Prozent erhöht, seit höchstens einem Monat ab Zugang der Mitteilung",
    "lapsed_risk": "Der Kunde nennt einen Grund, aus dem kein Risiko mehr besteht",
    "earlier_insurance": "Der andere Vertrag begann spätestens beim Abschluss dieses Vertrags, der Kunde wusste nichts von der doppelten Versicherung",
    "accepted_application": "Angenommener Antrag mit geklärter Identität, Annahmeregeln und Vertragsgrenze erneut geprüft",
    "withdrawal_period": "Vor dem Vertragsschluss jederzeit, danach innerhalb der Widerrufsfrist der Produktversion ab Zugang von "
                         "Versicherungsschein und Belehrung",
    "cure_payment": "Der im Kündigungsschreiben genannte Betrag ist innerhalb eines Monats nach dessen Zugang gezahlt, der Erstbeitrag bis zum Zugang des Rücktritts",
    "own_cancellation": "Erfasste Kündigung. Kunden nehmen nur ihre eigene zurück, bis zum Tag vor dem Vertragsende. "
                        "Der Versicherer stimmt dem vorab zu",
    "recent_claim_decision": "Entscheidung über einen Schaden des heutigen Versicherungsnehmers zu diesem Vertrag oder Klage gegen ihn dazu, "
                             "solange die Frist der Produktversion ab Zugang läuft",
}


@dataclass(frozen=True)
class Consequence:
    code: str
    description: str
    state: str = "implemented"
    after_end: bool = False  # Gilt auch für Verträge, die für den Kunden bereits beendet sind
    without_contract: bool = False  # Tritt auch ein, wenn noch kein Vertrag besteht


CONSEQUENCES = {item.code: item for item in (
    Consequence("end_contract", "Vertrag endet zum Wirksamkeitsdatum. Spätere Änderungen werden zurückgenommen."),
    Consequence("confirm_cancellation", "Kündigungsbestätigung erstellen."),
    Consequence("insurer_cancellation_letter", "Kündigungs- oder Rücktrittsschreiben des Versicherers erstellen."),
    Consequence("offer_cure", "Betrag festhalten, dessen Zahlung die Kündigung oder den Rücktritt unwirksam macht. Nach einer Kündigung innerhalb eines Monats, beim Rücktritt nur bis zu dessen Zugang."),
    Consequence("adjust_disclosed_risk", "Richtige Angabe in den Vertrag übernehmen und den Beitrag ab dem Tag der Regel neu berechnen."),
    Consequence("disclosure_letter", "Erklärung mit Umständen, Rechtsgrundlage, Bewertung und weiteren Wegen erstellen, bei einer Erhöhung um mehr als 10 Prozent mit Kündigungsrecht."),
    Consequence("settle_premium", "Beitrag taggenau ausgleichen und ausgeglichene Mahnverfahren beenden."),
    Consequence("reprice_birth_date", "Alter und Beitrag aus dem berichtigten Geburtsdatum neu berechnen."),
    Consequence("endorsement_letters", "Nachtrag je neu gespeichertem Vertragsstand erstellen."),
    Consequence("agree_payment_frequency", "Zahlweise für die folgenden Versicherungsjahre speichern."),
    Consequence("payment_frequency_letter", "Bestätigung der Zahlweise erstellen."),
    Consequence("store_mandate", "Mandat speichern und ein bisheriges beenden."),
    Consequence("mandate_letter", "Mandatsbestätigung mit maskierter IBAN erstellen."),
    Consequence("end_mandate", "Mandat beenden."),
    Consequence("mandate_revocation_letter", "Bestätigung des Mandatswiderrufs erstellen."),
    Consequence("transfer_contract", "Vertrag mit den Merkmalen des neuen Kunden fortführen und neu berechnen."),
    Consequence("holder_change_letters", "Bisherigen Kunden informieren, neuem Kunden einen Versicherungsschein ausstellen."),
    Consequence("change_tariff", "Vertrag ab dem Wechseltag mit der neuen Produktversion führen und neu berechnen."),
    Consequence("adjust_premium", "Beitrag ab dem Anpassungstag mit Prozentsatz und Alter an diesem Tag neu berechnen."),
    Consequence("reverse_adjustment", "Anpassung zurücknehmen und spätere Vertragsstände ohne sie neu berechnen."),
    Consequence("adjustment_letter", "Mitteilung mit altem und neuem Beitrag erstellen, bei einem Anstieg mit Sonderkündigungsrecht."),
    Consequence("pause_dunning", "Mahnungen gegen den Kunden anhalten, bis die Meldung zurückgenommen wird.", after_end=True),
    Consequence("suspend_mandate", "Mandat des Kunden nicht verwenden, bis die Meldung zurückgenommen wird.", after_end=True),
    Consequence("lock_portal_access", "Portalzugang des Kunden sperren, bis die Meldung zurückgenommen wird.", after_end=True),
    Consequence("death_letter", "Ansprechpartner über Vertrag und Kontostand informieren."),
    Consequence("restore_contract", "Vertragsstand vor der Meldung wiederherstellen. Vorgänge einer Fortführung werden zurückgenommen."),
    Consequence("death_retraction_letters", "Kunden und Personen einer aufgehobenen Fortführung informieren."),
    Consequence("renew_contract", "Vertrag um die Laufzeit der Produktregel verlängern und mit dem Alter zu diesem Tag neu berechnen."),
    Consequence("renewal_letter", "Mitteilung mit neuem Zeitraum, Beitrag und Kündigungsfrist erstellen."),
    Consequence("bill_renewal", "Rechnung für das erste Jahr des neuen Zeitraums erstellen."),
    Consequence("open_claim", "Schaden mit Schadennummer, Teilschäden und den unveränderten Angaben der Meldung anlegen."),
    Consequence("add_claim_item", "Weiteren Teilschaden mit den unveränderten Angaben anlegen."),
    Consequence("assign_claim_contract", "Vertrag und Schadentag festhalten."),
    Consequence("assess_claim_items", "Je Teilschaden Schadenart, Vertragsstand am Schadentag, Leistungsgrenze, alle deckenden Leistungen und den Befund festhalten."),
    Consequence("add_dialogue_entry", "Antwort oder Abschluss des Schadendialogs unverändert mit Frage und Versionen speichern."),
    Consequence("confirm_claim_coverage", "Von einer Person festgelegte Leistungen oder den Befund „nicht gedeckt“ mit Begründung festhalten."),
    Consequence("claim_coverage_letter", "Kunden informieren, wenn sich Schadenart oder Deckung geändert haben oder eine Entscheidung entfällt."),
    Consequence("update_claim_reserves", "Reserve je Teilschaden bilden oder an Deckung und Entscheidung anpassen."),
    Consequence("open_claim_defence", "Klage mit Gericht, Forderung und betroffenen Teilschäden als Verfahren speichern, zuständige Person ohne Beteiligung an einem Streit mit dem Kunden bestimmen und Kostenreserve bilden."),
    Consequence("claim_defence_letter", "Verteidigung und Übernahme ihrer Kosten bestätigen, Aufgaben des Kunden nennen und auf eine Forderung über der Leistungsgrenze hinweisen."),
    Consequence("claim_receipt", "Eingangsbestätigung mit Schadennummer und Deckung je Teilschaden erstellen."),
    Consequence("claim_item_receipt", "Nachmeldung eines Teilschadens mit seiner Deckung bestätigen."),
    Consequence("claim_assignment_letter", "Kunden informieren, wenn sich Vertrag, Schadentag, Schadenart oder Deckung geändert haben "
                "oder eine Entscheidung entfällt."),
    Consequence("start_claim_review", "Prüfung mit der zuständigen Person festhalten."),
    Consequence("decide_claim_items", "Entscheidung je Teilschaden mit Betrag, Begründung und Deckungsprüfung festhalten."),
    Consequence("record_case_reason", "Aufbereitung des Falls, gewählte Begründung aus dem Katalog oder Freitext mit dem Hinweis, was fehlt, festhalten. Entfällt nach Einspruch und Verfahren, sie begründen selbst."),
    Consequence("record_claim_demand", "Bestätigten Hergang, Verantwortung, Beteiligung eines Kindes, Empfänger und je Teilschaden Forderung, Rechnung und Beleg festhalten. Danach prüft die Regel für kleine Schäden."),
    Consequence("record_advance_request", "Verlangen eines Abschlags mit Zeitpunkt und Weg festhalten."),
    Consequence("answer_advance_request", "Abschlag je Teilschaden oder Ablehnung mit gesetzlichem Grund und Begründung festhalten. Der Teilschaden bleibt offen."),
    Consequence("claim_advance_letter", "Kunden über Abschlag und Anrechnung oder über die Ablehnung informieren."),
    Consequence("propose_claim_payment", "Zahlung des offenen Betrags mit Empfänger zur Freigabe vorschlagen."),
    Consequence("pay_claim_item", "Freigabe festhalten und die Zahlung buchen."),
    Consequence("claim_payment_letter", "Kunden über Betrag und Art des Empfängers informieren."),
    Consequence("book_claim_repayment", "Rückzahlung auf eine Rückforderung buchen."),
    Consequence("waive_claim_reclaim", "Verzicht auf den Teil der Rückforderung speichern, den das Gericht nicht zuspricht oder ein Vergleich erlässt."),
    Consequence("claim_decision_letter", "Kunden über Ergebnis, Betrag und Begründung je Teilschaden informieren."),
    Consequence("issue_contract", "Vertrag zum Antrag anlegen und den Antrag als policiert festhalten."),
    Consequence("policy_letter", "Versicherungsschein mit Bedingungen, Vertragsinformationen und Widerrufsbelehrung erstellen."),
    Consequence("first_invoice", "Rechnung für das erste Versicherungsjahr erstellen."),
    Consequence("invite_to_portal", "Einladung ins Kundenportal vormerken. Der Versand folgt, sofern noch kein Konto besteht."),
    Consequence("revoke_application", "Antrag als widerrufen festhalten.", without_contract=True),
    Consequence("revoke_contract", "Vertrag ab Beginn aufheben. Nach Zustimmung zum Beginn vor Fristende oder einem Schaden erst mit Ablauf des Eingangstags. Spätere Änderungen werden zurückgenommen."),
    Consequence("order_refund", "Erstattung des Guthabens innerhalb von 30 Tagen beauftragen, auf das Konto des Mandats, sonst fragt das Schreiben nach einem Konto."),
    Consequence("withdrawal_letters", "Widerruf mit Folgen und Erstattung bestätigen, Personen einer dadurch entfallenen Übertragung informieren."),
    Consequence("withdraw_cancellation", "Erfasstes Vertragsende aufheben. Dadurch entfallene Änderungen und eine zuvor ersetzte Kündigung des Kunden gelten wieder."),
    Consequence("cure_letter", "Kunden über die unwirksame Kündigung und den Fortbestand informieren."),
    Consequence("reinstatement_letter", "Fortbestand des Vertrags bestätigen."),
    Consequence("change_address", "Anschrift im Vertrag ändern und den Beitrag nach Produktregel neu berechnen."),
    Consequence("change_household", "Familienstand oder Kinderzahl ändern und den Beitrag nach Produktregel neu berechnen."),
    Consequence("reject_claim_payment", "Ablehnung des Zahlungsvorschlags mit Begründung festhalten."),
    Consequence("add_claim_statement", "Ergänzung unverändert zum Schaden speichern."),
    Consequence("add_claim_note", "Interne Notiz zum Schaden speichern."),
)}


@dataclass(frozen=True)
class BusinessEvent:
    code: str
    label: str
    initiator: str
    consequences: tuple[str, ...]  # Reihenfolge der Ausführung
    state: str = "implemented"
    effective_rule: str = "any_day"
    notice_days: int | None = None  # None: Fristen stehen in den Produktfristen
    notice_months: int = 0  # Gesetzliche Frist in Monaten. Es gilt die für den Kunden längere Frist
    delivery_days: int = 0  # Zeit bis zum Zugang. Erst danach beginnt die Vorfrist
    legal_basis: str = ""  # Vorschriften für die Rechtsprüfung, etwa „§§ 11, 18 VVG“
    preconditions: tuple[str, ...] = ()
    category: str = "termination"
    transitions: tuple[Transition, ...] = ()  # Von welchen Zuständen der Vorfall in welche führt

    def __post_init__(self):
        if not self.code or not self.label or self.initiator not in INITIATORS \
                or self.state not in STATES or self.category not in CATEGORIES:
            raise ValueError("Kennung, Bezeichnung, Auslöser und Stand eines Vorfalls werden benötigt.")
        if self.effective_rule not in EFFECTIVE_RULES or not set(self.preconditions) <= set(PRECONDITIONS):
            raise ValueError("Unbekannte Wirksamkeitsregel oder Voraussetzung.")
        if self.notice_days is not None and (type(self.notice_days) is not int or not 0 <= self.notice_days <= 3650):
            raise ValueError("Ungültige Vorfrist.")
        if any(type(n) is not int or not 0 <= n <= 12 for n in (self.notice_months, self.delivery_days)):
            raise ValueError("Ungültige Monatsfrist oder Zeit bis zum Zugang.")
        if self.notice_days is None and (self.notice_months or self.delivery_days):
            raise ValueError("Monatsfrist und Zugang benötigen eine eigene Vorfrist.")
        if not self.consequences or len(set(self.consequences)) != len(self.consequences) \
                or not set(self.consequences) <= set(CONSEQUENCES):
            raise ValueError("Jeder Vorfall benötigt eindeutige, bekannte Folgen.")
        if self.state == "implemented" and any(CONSEQUENCES[c].state != "implemented" for c in self.consequences):
            raise ValueError("Ein umgesetzter Vorfall darf keine nur geplante Folge haben.")
        self.paths()

    def paths(self):
        return paths(self.code, self.transitions)

    def earliest(self, today):
        """Frühester Tag nach Zugang und Vorfrist."""
        received = today + timedelta(days=self.delivery_days)
        return max(received + timedelta(days=self.notice_days), months_later(received, self.notice_months))


def _by_code(events):
    result = {event.code: event for event in events}
    if len(result) != len(events):
        raise ValueError("Vorfälle benötigen eindeutige Kennungen.")
    return result


@dataclass(frozen=True)
class LineEventCatalog:
    line_id: str
    version: str
    events: tuple[BusinessEvent, ...]

    def __post_init__(self):
        if not self.line_id or not self.version or not self.events:
            raise ValueError("Sparte, Katalogversion und Vorfälle werden benötigt.")
        _by_code(self.events)
        if not all(event.transitions for event in self.events):
            raise ValueError("Jeder Vorfall einer Sparte benötigt seine Zustandsübergänge.")


@dataclass(frozen=True)
class ProductEventCatalog:
    product_id: str
    version: str
    line: LineEventCatalog
    codes: tuple[str, ...]
    overrides: tuple[BusinessEvent, ...] = ()

    def __post_init__(self):
        if not self.product_id or not self.version:
            raise ValueError("Produkt und Katalogversion werden benötigt.")
        if not self.codes or len(set(self.codes)) != len(self.codes) or not set(self.codes) <= set(_by_code(self.line.events)):
            raise ValueError("Produktvorfälle müssen eindeutig in der Sparte definiert sein.")
        if not set(_by_code(self.overrides)) <= set(self.codes):
            raise ValueError("Abweichungen sind nur für ausgewählte Vorfälle möglich.")

    def events(self, initiator=None, category=None):
        """Wirksame Definitionen nach Anwendung der Produktabweichungen."""
        merged = {**_by_code(self.line.events), **_by_code(self.overrides)}
        return tuple(merged[code] for code in self.codes
                     if initiator in (None, merged[code].initiator) and category in (None, merged[code].category))

    def resolve(self, code, initiator, category="termination"):
        for event in self.events(initiator, category):
            if isinstance(code, str) and event.code == code and event.state == "implemented":
                return event
        raise ValueError("Dieser Vorgang ist für die Produktversion nicht vorgesehen.")

    def describe(self):
        return {"version": self.version, "line_version": self.line.version, "events": [{
            "code": e.code, "label": e.label, "initiator": e.initiator, "category": e.category, "state": e.state,
            "effective_rule": EFFECTIVE_RULES[e.effective_rule], "notice_days": e.notice_days,
            "notice_months": e.notice_months, "delivery_days": e.delivery_days, "legal_basis": e.legal_basis,
            "paths": e.paths(),
            "preconditions": [PRECONDITIONS[p] for p in e.preconditions],
            "consequences": [{"code": c, "description": CONSEQUENCES[c].description, "state": CONSEQUENCES[c].state,
                              "after_end": CONSEQUENCES[c].after_end, "without_contract": CONSEQUENCES[c].without_contract}
                             for c in e.consequences],
        } for e in self.events()]}
