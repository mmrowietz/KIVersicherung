"""Vorgänge, die für alle Sparten gleich ablaufen: Antrag, Kunde, Zahlung, Dokumente, Konten und Aufsicht.

Sie gehören zu keinem Vertragstarif. Ihre Folgen führt der jeweilige Ablauf selbst aus, dieser Katalog beschreibt sie.
Vorgänge am Vertrag und am Schaden stehen im Katalog der Produktversion und werden von ihm gesteuert.
"""
from dataclasses import dataclass

from ..modules.products.states import Transition as T
from ..modules.products.states import paths

VERSION = "uebergreifend-vorfaelle-v2"
CATEGORIES = ("application", "customer", "billing", "termination", "change", "claim", "operation", "account", "compliance")
INITIATORS = ("customer", "insurer", "third_party", "user")  # user: Inhaber eines Kontos
NOW = "Sofort mit der Erfassung"
DAILY = "Am Tag des Tageslaufs"


@dataclass(frozen=True)
class GeneralEvent:
    code: str
    label: str
    category: str
    initiator: str
    consequences: tuple[str, ...]  # Reihenfolge der Ausführung
    transitions: tuple[T, ...]
    effective: str = NOW
    preconditions: tuple[str, ...] = ()
    state: str = "implemented"

    def __post_init__(self):
        if not self.code or not self.label or self.category not in CATEGORIES or self.initiator not in INITIATORS \
                or self.state not in ("implemented", "planned") or not self.consequences or not self.effective:
            raise ValueError("Kennung, Bezeichnung, Auslöser, Wirksamkeit und Folgen eines Vorgangs werden benötigt.")
        if not self.transitions:
            raise ValueError("Jeder Vorgang benötigt seine Zustandsübergänge.")
        self.paths()

    def paths(self):
        return paths(self.code, self.transitions)

    def describe(self):
        return {"code": self.code, "label": self.label, "initiator": self.initiator, "category": self.category, "state": self.state,
                "effective_rule": self.effective, "notice_days": None, "paths": self.paths(),
                "preconditions": list(self.preconditions),
                "consequences": [{"code": None, "description": text, "state": self.state, "after_end": False, "without_contract": False}
                                 for text in self.consequences]}


_DECIDED = (("accepted", "Erklärung ist rechtzeitig"), ("rejected", "Frist abgelaufen oder Vertrag übergegangen"), ("repeated", "Früherer Widerruf ist bereits wirksam"),
            ("unmatched", "Name und Nummer passen nicht zusammen"))
_NEW_CUSTOMER = T("customer_record", ("none",), "active", "Kein passender Kunde vorhanden")
_CHECKED = (T("application", ("identity_review",), "accepted", "Annahmeregeln und Vertragsgrenze erfüllt"), T("application", ("identity_review",), "rejected", "Annahmeregeln oder Vertragsgrenze nicht erfüllt"))
_LOCKS = T("portal_access", ("open",), "locked")
_SESSIONS_END = T("session", ("active",), "ended")
_SECOND_PERSON = "Freigabe durch eine zweite Person"
_REASON = "Begründung"
_ADMIN = "Nur mit der Rolle admin"
_LEGAL = "Nur mit der Rolle legal"
_FINDING_AFFECTED = T("compliance_finding", ("released",), "recheck", "Freigegebener Befund ist betroffen")

EVENTS = (
    # Angebot und Antrag
    GeneralEvent("premium_calculation", "Beitragsberechnung", "application", "customer",
                 ("Beitrag mit den Angaben und der Produktversion berechnen.", "Eingaben und Ergebnis ohne Bezug zur Person speichern."),
                 (T("premium_calculation", ("none",), "stored"),), preconditions=("Produktversion im Neugeschäft",)),
    GeneralEvent("offer_creation", "Angebot", "application", "customer",
                 ("Beitrag berechnen.", "Angaben, Beitrag, Beginn und letzten Gültigkeitstag speichern."),
                 (T("offer", ("none",), "open"),), "30 Tage gültig, längstens bis zum Versicherungsbeginn",
                 ("Produktversion bietet für die Angaben einen Beitrag",)),
    GeneralEvent("offer_acceptance", "Annahme eines Angebots", "application", "customer",
                 ("Angebot verbrauchen.", "Antrag mit denselben Angaben und demselben Beitrag einreichen."),
                 (T("offer", ("open",), "accepted"),), preconditions=("Angebot ist noch gültig",)),
    GeneralEvent("application_submission", "Antrag", "application", "customer",
                 ("Antrag und Beitragsberechnung speichern.", "Person mit bestehenden Kunden abgleichen, sonst Kunden anlegen.",
                  "Annahmeregeln und Vertragsgrenze prüfen und die Entscheidung speichern."),
                 (T("application", ("none",), "accepted", "Annahmeregeln und Vertragsgrenze erfüllt"), T("application", ("none",), "rejected", "Annahmeregeln oder Vertragsgrenze nicht erfüllt"),
                  T("application", ("none",), "identity_review", "Ähnlicher Kunde vorhanden"), _NEW_CUSTOMER),
                 "Zum beantragten Versicherungsbeginn"),
    GeneralEvent("identity_resolution", "Klärung der Kundenidentität", "application", "insurer",
                 ("Bestehenden Kunden zuordnen oder Neuanlage bestätigen.", "Annahmeregeln und Vertragsgrenze prüfen und die Entscheidung speichern."),
                 (*_CHECKED, T("customer_record", ("none",), "active", "Neuanlage bestätigt"))),
    GeneralEvent("application_assignment", "Zuordnung eines Altantrags", "application", "insurer",
                 ("Kunden zuordnen oder anlegen.", "Annahmeregeln und Vertragsgrenze prüfen und die Entscheidung speichern."),
                 (T("application", ("unassigned",), "accepted", "Annahmeregeln und Vertragsgrenze erfüllt"),
                  T("application", ("unassigned",), "rejected", "Annahmeregeln oder Vertragsgrenze nicht erfüllt"), _NEW_CUSTOMER),
                 preconditions=("Antrag ohne Kunden und ohne laufende Identitätsprüfung",)),
    GeneralEvent("application_rejection", "Ablehnung vor dem Vertragsbeginn", "application", "insurer",
                 ("Ablehnung mit Grund und Regelversion speichern. Es entsteht kein Vertrag.",),
                 (T("application", ("accepted",), "rejected"),),
                 preconditions=("Annahmeregeln oder Vertragsgrenze sind bei der erneuten Prüfung nicht mehr erfüllt",)),
    # Kunde und Datenschutz
    GeneralEvent("customer_change", "Änderung von Kundendaten", "customer", "customer",
                 ("Neue Kundenversion mit Wirksamkeit und Begründung speichern.", "Bei einem Umzug je Vertrag den Vorgang „Umzug“ ausführen."),
                 (T("customer_record", ("active",), None),), "Ab dem gewählten Tag", (_REASON,)),
    GeneralEvent("customer_merge", "Zusammenführung von Kunden", "customer", "insurer",
                 ("Beide Datensätze verbinden. Es gilt der Zielkunde.",), (T("customer_record", ("active",), "merged"),),
                 preconditions=("Gleiches oder fehlendes Geburtsdatum", "Vertragsgrenze bleibt eingehalten", _REASON)),
    GeneralEvent("customer_merge_reversal", "Rücknahme einer Zusammenführung", "customer", "insurer",
                 ("Datensätze wieder trennen. Die Zusammenführung bleibt gespeichert.",), (T("customer_record", ("merged",), "active"),),
                 preconditions=(_REASON,)),
    GeneralEvent("customer_disclosure", "Auskunft über gespeicherte Daten", "customer", "customer",
                 ("Alle Daten des Kunden ohne Angaben zu Dritten zusammenstellen.", "Auskunft ohne Inhalte protokollieren."),
                 (T("processing", ("open", "restricted"), None),), preconditions=(_REASON,)),
    GeneralEvent("erasure_request", "Löschersuchen", "customer", "customer",
                 ("Ersuchen mit Ergebnis und Frist speichern.", "Verarbeitung bis zur Löschung einschränken."),
                 (T("processing", ("open",), "restricted", "Kein laufender Vertrag"), T("processing", ("restricted",), None),
                  T("processing", ("open",), "open", "Laufender Vertrag, das Ersuchen wird abgelehnt"), _LOCKS), preconditions=(_REASON,)),
    GeneralEvent("processing_restriction", "Einschränkung der Verarbeitung", "customer", "insurer",
                 ("Maßnahme speichern. Änderungen und Portalzugang sind gesperrt.",),
                 (T("processing", ("open",), "restricted"), _LOCKS), preconditions=("Kein laufender Vertrag", _REASON)),
    GeneralEvent("processing_release", "Aufhebung der Einschränkung", "customer", "insurer",
                 ("Ende der Maßnahme speichern.",),
                 (T("processing", ("restricted",), "open"), T("portal_access", ("locked",), "open", "Kein anderer Sperrgrund")),
                 preconditions=(_REASON,)),
    GeneralEvent("erasure_hold_placement", "Löschsperre setzen", "customer", "insurer", ("Löschsperre speichern.",),
                 (T("erasure_hold", ("none",), "active"),), preconditions=(_REASON,)),
    GeneralEvent("erasure_hold_release", "Löschsperre aufheben", "customer", "insurer", ("Ende der Löschsperre speichern.",),
                 (T("erasure_hold", ("active",), "none"),), preconditions=(_REASON,)),
    GeneralEvent("erasure_preview", "Vorschau eines Löschlaufs", "customer", "insurer",
                 ("Fällige Einträge ermitteln und speichern. Es wird nichts gelöscht.",),
                 (T("erasure_run", ("none",), "pending"), T("erasure_run", ("pending",), "outdated", "Neue Vorschau ersetzt die bisherige")),
                 preconditions=(_ADMIN,)),
    GeneralEvent("erasure_approval", "Freigabe eines Löschlaufs", "customer", "insurer",
                 ("Freigabe festhalten.", "Jeden Eintrag erneut prüfen und in eigener Transaktion löschen oder überspringen.",
                  "Reine Kundenkonten gelöschter Kunden entfernen."),
                 (T("erasure_run", ("pending",), "approved"),
                  T("customer_record", ("active", "deceased", "merged"), "erased", "Aufbewahrungsfrist abgelaufen, keine Löschsperre"),
                  T("portal_access", ("open",), "locked", "Kunde ist gelöscht"),
                  T("account", ("start_password", "active", "disabled"), "none", "Reines Kundenkonto eines gelöschten Kunden"),
                  T("delivery", ("pending", "held", "failed"), "closed", "Dokument ist gelöscht"),
                  T("premium_calculation", ("stored",), "none", "Älter als die Aufbewahrungsfrist")),
                 preconditions=(_ADMIN, "Neueste Vorschau")),
    GeneralEvent("erasure_rejection", "Verwerfen eines Löschlaufs", "customer", "insurer", ("Ablehnung mit Begründung festhalten.",),
                 (T("erasure_run", ("pending",), "rejected"),), preconditions=(_ADMIN, "Neueste Vorschau", _REASON)),
    # Widerruf und Erstattung. Die Folgen am Vertrag stehen im Vorgang application_withdrawal der Produktversion.
    GeneralEvent("withdrawal_declaration", "Eingang einer Widerrufserklärung", "application", "customer",
                 ("Erklärung mit Eingangszeit speichern und sofort bestätigen.", "Antrag oder Vertrag über Name und Nummer zuordnen.",
                  "Frist prüfen und den Widerruf ausführen oder mit Begründung ablehnen."),
                 (*(T("withdrawal", ("none",), state, text) for state, text in _DECIDED),
                  T("withdrawal", ("none",), "pending", "Prüfung gescheitert")), preconditions=("Name, Nummer und E-Mail oder Anmeldung im Kundenportal",)),
    GeneralEvent("withdrawal_supplement", "Berichtigung einer Widerrufserklärung", "application", "customer",
                 ("Berichtigten Namen oder berichtigte Nummer speichern.", "Zuordnung und Prüfung mit dem ersten Eingang wiederholen."),
                 tuple(T("withdrawal", ("unmatched",), state, text) for state, text in _DECIDED),
                 preconditions=("Höchstens 14 Tage nach dem Eingang", "Name oder Nummer bleibt gleich")),
    GeneralEvent("withdrawal_check", "Wiederholte Prüfung eines Widerrufs", "application", "insurer",
                 ("Offene Erklärung mit dem ersten Eingang prüfen.",),
                 tuple(T("withdrawal", ("pending",), state, text) for state, text in _DECIDED), DAILY),
    GeneralEvent("refund_order", "Erstattung eines späteren Guthabens", "billing", "insurer",
                 ("Guthaben zu einem widerrufenen Vertrag feststellen.", "Erstattung beauftragen und den Kunden informieren."),
                 (T("refund", ("none",), "ordered", "Gültiges Mandat"), T("refund", ("none",), "account_missing", "Kein bekanntes Konto")),
                 preconditions=("Zahlungseingang nach dem Widerruf oder geringerer Beitrag nach einer Schadenentscheidung",)),
    GeneralEvent("refund_account", "Konto für eine Erstattung", "billing", "customer", ("Kontoinhaber und IBAN zur Erstattung speichern.",),
                 (T("refund", ("account_missing",), "ordered"),), preconditions=("Nur angemeldet im Kundenportal", "Offene Erstattung")),
    GeneralEvent("refund_payout", "Auszahlung einer Erstattung", "billing", "insurer",
                 ("Aktuelles Guthaben auf das festgehaltene Konto auszahlen und buchen.", "Kunden informieren."),
                 (T("refund", ("ordered",), "paid", "Guthaben besteht"), T("refund", ("ordered",), "settled", "Kein Guthaben mehr"),
                  T("payment", ("none",), "booked", "Guthaben besteht")), DAILY,
                 ("Auftrag aus einem wirksamen Widerruf", "Konto aus dem Mandat oder vom angemeldeten Kunden")),
    # Rechnung, Zahlung und Mahnung
    GeneralEvent("invoice_creation", "Folgerechnung", "billing", "insurer",
                 ("Je fehlendem Versicherungsjahr eine Rechnung mit den Raten der Zahlweise erstellen.", "Rechnungsdokument erstellen."),
                 (T("invoice", ("none",), "open"),), "30 Tage vor dem Versicherungsjahr", ("Vertrag läuft in diesem Jahr",)),
    GeneralEvent("payment_receipt", "Zahlungseingang", "billing", "customer",
                 ("Zahlung buchen und offene Forderungen ausgleichen, die älteste zuerst.", "Ausgeglichene Mahnverfahren beenden."),
                 (T("payment", ("none",), "booked"), T("invoice", ("open",), "settled", "Vollständig bezahlt"), T("invoice", ("open",), "open", "Teilzahlung"),
                  T("dunning_case", ("first_notice", "second_notice"), "ended", "Gemahnte Forderungen sind ausgeglichen")), "Am Buchungstag"),
    GeneralEvent("payment_payout", "Auszahlung eines Guthabens", "billing", "insurer", ("Auszahlung mit Begründung buchen.",),
                 (T("payment", ("none",), "booked"),), "Am Buchungstag", ("Höchstens das vorhandene Guthaben", _REASON)),
    GeneralEvent("payment_reversal", "Rücklastschrift oder Korrektur einer Buchung", "billing", "insurer",
                 ("Gegenbuchung in voller Höhe erfassen.", "Forderungen erneut ausgleichen."),
                 (T("payment", ("booked",), "reversed"), T("invoice", ("settled",), "open", "Die Zahlung hatte die Rechnung ausgeglichen")),
                 "Am Buchungstag", ("Buchung ist noch nicht zurückgebucht", _REASON)),
    GeneralEvent("dunning_notice", "Mahnung", "billing", "insurer",
                 ("Ausgeglichene Verfahren beenden.", "Mahnung mit neuer Zahlungsfrist von 14 Tagen erstellen."),
                 (T("dunning_case", ("none",), "first_notice"), T("dunning_case", ("first_notice",), "second_notice")), DAILY,
                 ("Forderung oder letzte Zahlungsfrist ist überfällig", "Keine Mahnsperre und keine Todesfallmeldung")),
    GeneralEvent("dunning_hold_placement", "Mahnsperre setzen", "billing", "insurer", ("Sperre mit Begründung und optionalem Ende speichern.",),
                 (T("dunning_hold", ("none",), "active"),), preconditions=(_REASON,)),
    GeneralEvent("dunning_hold_release", "Mahnsperre aufheben", "billing", "insurer", ("Ende der Sperre mit Begründung speichern.",),
                 (T("dunning_hold", ("active",), "none"),), preconditions=(_REASON,)),
    # Vorbereitung von Vorgängen am Vertrag
    GeneralEvent("termination_proposal", "Vorschlag einer Kündigung wegen Zahlungsverzugs", "termination", "insurer",
                 ("Je Mahnverfahren höchstens einen Vorschlag speichern. Gekündigt wird erst durch eine Person.",),
                 (T("termination_proposal", ("none",), "open"),), DAILY, ("Letzte Mahnfrist abgelaufen, Forderung offen, keine Mahnsperre",)),
    GeneralEvent("termination_proposal_rejection", "Ablehnung eines Kündigungsvorschlags", "termination", "insurer",
                 ("Ablehnung mit Begründung speichern.",), (T("termination_proposal", ("open",), "rejected"),), preconditions=(_REASON,)),
    GeneralEvent("adjustment_preview", "Vorschau einer Beitragsanpassung", "change", "insurer",
                 ("Prozentsatz, Stichtag, Bestand und erwartete Beiträge speichern. Kein Vertrag wird geändert.",),
                 (T("adjustment_run", ("none",), "pending"),), "Stichtag innerhalb eines Jahres",
                 ("Höchstens 20 Prozent", "Ein Jahr Abstand zur letzten Anpassung", _REASON)),
    GeneralEvent("adjustment_approval", "Freigabe einer Beitragsanpassung", "change", "insurer",
                 ("Freigabe speichern. Danach führt der Tageslauf je Vertrag „Beitragsanpassung im Bestand“ aus.",),
                 (T("adjustment_run", ("pending",), "approved"),), preconditions=(_SECOND_PERSON,)),
    GeneralEvent("adjustment_rejection", "Verwerfen einer Beitragsanpassung", "change", "insurer", ("Ablehnung mit Begründung speichern.",),
                 (T("adjustment_run", ("pending",), "rejected"),), preconditions=(_REASON,)),
    GeneralEvent("claim_analysis", "Automatische Auswertung der Schadenangaben", "claim", "insurer",
                 ("Angaben und Unterlagen auswerten.", "Deckung einschätzen, Leistungsversprechen nennen und begründen."),
                 (T("claim_analysis", ("none",), "proposed"),), state="planned"),
    GeneralEvent("claim_analysis_review", "Prüfung der automatischen Auswertung", "claim", "insurer",
                 ("Vorschläge übernehmen oder verwerfen. Die Entscheidung bleibt bei der Sachbearbeitung.",),
                 (T("claim_analysis", ("proposed",), "reviewed"),), state="planned"),
    # Dokumente und Prüflisten
    GeneralEvent("document_delivery", "Zustellversuch", "operation", "insurer",
                 ("Portal oder Post wählen.", "Dokument zustellen und das Ergebnis festhalten."),
                 (T("delivery", ("pending",), "delivered", "Zustellung erfolgreich"), T("delivery", ("pending",), "pending", "Versuch gescheitert, weitere sind möglich"),
                  T("delivery", ("pending",), "failed", "Dritter Versuch gescheitert")), DAILY, ("Empfänger ist nicht gesperrt",)),
    GeneralEvent("delivery_retry", "Erneute Freigabe des Versands", "operation", "insurer", ("Drei weitere Versuche freigeben.",),
                 (T("delivery", ("failed",), "pending"),), preconditions=(_REASON,)),
    GeneralEvent("delivery_closure", "Versand ohne Zustellung schließen", "operation", "insurer", ("Auftrag mit Begründung schließen.",),
                 (T("delivery", ("failed", "held"), "closed"),), preconditions=(_REASON,)),
    GeneralEvent("event_evaluation", "Auswertung eines Vertragsereignisses", "operation", "insurer",
                 ("Prüfen, ob die erwarteten Dokumente entstanden sind.", "Ergebnis mit Regelversion speichern."),
                 (T("contract_event", ("pending",), "completed", "Erwartete Dokumente sind entstanden"),
                  T("contract_event", ("pending",), "review", "Import, unbekanntes Ereignis, fehlendes Dokument oder entfallene Kundenänderung")), DAILY),
    GeneralEvent("event_review_closure", "Abschluss eines Eintrags der Prüfliste", "operation", "insurer",
                 ("Abschluss mit Begründung speichern. Am Vertrag ändert sich nichts.",),
                 (T("contract_event", ("review",), "closed"),), preconditions=(_REASON,)),
    # Konten
    GeneralEvent("login", "Anmeldung", "account", "user", ("Passwort prüfen und Versuch festhalten.", "Sitzung anlegen."),
                 (T("session", ("none",), "active"),),
                 preconditions=("Konto ist nicht gesperrt", "Weniger als fünf Fehlversuche in 15 Minuten", "Portalzugang des Kunden ist offen")),
    GeneralEvent("logout", "Abmeldung", "account", "user", ("Sitzung beenden.",), (_SESSIONS_END,)),
    GeneralEvent("password_change", "Änderung des eigenen Passworts", "account", "user",
                 ("Neues Passwort als Hash speichern.", "Alle Sitzungen beenden und eine neue anlegen."),
                 (T("account", ("start_password",), "active"), T("account", ("active",), None), _SESSIONS_END, T("session", ("none",), "active")),
                 preconditions=("Bisheriges Passwort",)),
    GeneralEvent("account_creation", "Anlage eines Kontos", "account", "insurer", ("Konto mit Rollen und Startpasswort anlegen.",),
                 (T("account", ("none",), "start_password", "Anlage über die Kontenverwaltung"), T("account", ("none",), "active", "Anlage über die Kommandozeile")),
                 preconditions=(_ADMIN,)),
    GeneralEvent("account_role_change", "Änderung der Rollen", "account", "insurer", ("Rollen ersetzen und protokollieren.",),
                 (T("account", ("start_password", "active", "disabled"), None),), preconditions=(_ADMIN, "Ein aktiver Admin bleibt erhalten")),
    GeneralEvent("account_disabling", "Sperrung eines Kontos", "account", "insurer", ("Konto sperren und alle Sitzungen beenden.",),
                 (T("account", ("start_password", "active"), "disabled"), _SESSIONS_END),
                 preconditions=(_ADMIN, "Ein aktiver Admin bleibt erhalten")),
    GeneralEvent("account_enabling", "Freigabe eines Kontos", "account", "insurer", ("Sperre aufheben.",),
                 (T("account", ("disabled",), "active", "Eigenes Passwort war gesetzt"), T("account", ("disabled",), "start_password", "Startpasswort wurde noch nicht geändert")),
                 preconditions=(_ADMIN,)),
    GeneralEvent("password_reset", "Zurücksetzen eines Passworts", "account", "insurer",
                 ("Startpasswort setzen.", "Alle Sitzungen beenden und eine Anmeldesperre aufheben."),
                 (T("account", ("start_password", "active"), "start_password", "Über die Kontenverwaltung"),
                  T("account", ("start_password", "active"), "active", "Über die Kommandozeile"),
                  T("account", ("disabled",), None, "Die Sperre bleibt bestehen"), _SESSIONS_END), preconditions=(_ADMIN,)),
    # Recht und Aufsicht
    GeneralEvent("compliance_assessment", "Beispielprüfung gegen Rechtsregeln", "compliance", "insurer",
                 ("Angaben prüfen und das Ergebnis anzeigen. Es wird nichts gespeichert.",), (T("compliance_finding", ("none",), None),)),
    GeneralEvent("legal_source_update", "Abruf einer Rechtsquelle", "compliance", "insurer",
                 ("Quelle abrufen und auf Änderungen prüfen.", "Neue Fassung mit ihren Vorschriften, Gültigkeit und Abrufzeit speichern.",
                  "Ergebnis des Abrufs festhalten, auch wenn er scheitert."),
                 (T("legal_source", ("none",), "current"), T("legal_source", ("current",), "current", "Neue Fassung"),
                  T("legal_source", ("withdrawn",), "current", "Quelle veröffentlicht die Entscheidung erneut"),
                  T("legal_interpretation", ("released",), "recheck", "Freigegebene Interpretation ist betroffen"), _FINDING_AFFECTED),
                 preconditions=("Rechtsakt, Suchbegriff oder Aufsicht steht im Quellenregister",)),
    GeneralEvent("legal_decision_withdrawal", "Rückruf einer Entscheidung durch die Quelle", "compliance", "insurer",
                 ("Text aller Fassungen löschen.", "Kennung, Prüfsumme und Zeitpunkt als Nachweis behalten.", "Entscheidung nicht mehr an Vorschriften anzeigen."),
                 (T("legal_source", ("current",), "withdrawn"), T("legal_interpretation", ("released",), "recheck", "Freigegebene Interpretation ist betroffen"), _FINDING_AFFECTED),
                 preconditions=("Das Änderungsprotokoll der Quelle nennt die Entscheidung als gelöscht",)),
    GeneralEvent("position_classification", "Einordnung einer Aufsichtsposition", "compliance", "insurer",
                 ("Übernahme, Verhältnis zum Recht, Betroffenheit und Haltung mit Begründung zur neuesten Fassung speichern.",
                  "Frühere Einordnungen und Freigaben bleiben in der Historie.", "Der Wortlaut der Position bleibt unverändert."),
                 (T("position_classification", ("none",), "draft"), T("position_classification", ("draft", "released"), "draft", "Neue Einordnung")),
                 preconditions=("Position ist gespeichert", _REASON)),
    GeneralEvent("position_classification_release", "Freigabe einer Einordnung", "compliance", "insurer",
                 ("Freigabe mit Person und Zeitpunkt speichern.", "Kennzeichnung „nicht juristisch geprüft“ beibehalten."),
                 (T("position_classification", ("draft",), "released"),),
                 preconditions=(_LEGAL, "Einordnung gehört zur neuesten Fassung")),
    GeneralEvent("legal_interpretation_proposal", "Vorschlag einer Interpretation", "compliance", "insurer",
                 ("Jeden Beleg wörtlich gegen die gespeicherte Quelle prüfen. Ein falsches Zitat verhindert das Speichern.",
                  "Aussage, Begründung und Belege mit Richtung als neue Fassung speichern.", "Eine freigegebene Fassung gilt bis zur nächsten Freigabe weiter."),
                 (T("legal_interpretation", ("none",), "proposed"), T("legal_interpretation", ("proposed",), "superseded", "Neuerer Vorschlag"),
                  _FINDING_AFFECTED),
                 preconditions=("Vorschrift und Quellen sind gespeichert", "Mindestens ein Beleg stützt die Aussage")),
    GeneralEvent("legal_interpretation_release", "Freigabe einer Interpretation", "compliance", "insurer",
                 ("Freigabe oder erneute Bestätigung mit Person und Zeitpunkt speichern.", "Kennzeichnung „nicht juristisch geprüft“ beibehalten."),
                 (T("legal_interpretation", ("proposed",), "released"), T("legal_interpretation", ("recheck",), "released", "Erneut bestätigt"),
                  T("legal_interpretation", ("released", "recheck"), "superseded", "Neuere Fassung freigegeben"), _FINDING_AFFECTED,
                  T("compliance_finding", ("recheck",), "released", "Grundlage erneut bestätigt")),
                 preconditions=(_LEGAL, "Alle Belege stehen wörtlich in der neuesten Fassung ihrer Quelle", "Angezeigte Anlässe sind aktuell")),
    GeneralEvent("legal_interpretation_rejection", "Ablehnung einer Interpretation", "compliance", "insurer", ("Ablehnung mit Begründung speichern.",),
                 (T("legal_interpretation", ("proposed", "released", "recheck"), "rejected"), _FINDING_AFFECTED), preconditions=(_LEGAL, _REASON)),
    GeneralEvent("process_draft", "Beschreibung eines angedachten Prozesses", "compliance", "insurer",
                 ("Zweck, Ablauf, Entscheidungen und Daten als neue Fassung speichern.",),
                 (T("process_draft", ("none",), "stored"), T("process_draft", ("stored",), "stored", "Neue Fassung"), _FINDING_AFFECTED)),
    GeneralEvent("compliance_review", "Prüfauftrag zu einem Prozess", "compliance", "insurer",
                 ("Stand des Prüfgegenstands mit allen Prüfpunkten festhalten.", "Frage, Prüfzeitpunkt und Wortlaut der Vorschriften speichern."),
                 (T("compliance_review", ("none",), "stored"),), preconditions=("Gegenstand steht im Katalog oder ist als Entwurf beschrieben", "Vorschriften sind gespeichert")),
    GeneralEvent("compliance_finding_proposal", "Vorschlag eines Prüfbefunds", "compliance", "insurer",
                 ("Zitate wörtlich gegen die Vorschriften des Auftrags prüfen. Ein falsches Zitat verhindert das Speichern.",
                  "Befund mit Prüfpunkt, Ergebnis, Begründung, offenen Fragen und Interpretationen als neue Fassung speichern."),
                 (T("compliance_finding", ("none",), "proposed"), T("compliance_finding", ("proposed",), "superseded", "Neuerer Entwurf")),
                 preconditions=("Prüfgegenstand und Vorschriften sind seit dem Auftrag unverändert",)),
    GeneralEvent("compliance_approval", "Freigabe eines Prüfbefunds", "compliance", "insurer",
                 ("Freigabe oder erneute Bestätigung mit Person und Zeitpunkt speichern.", "Am geprüften Prozess ändert sich nichts."),
                 (T("compliance_finding", ("proposed",), "released"), T("compliance_finding", ("recheck",), "released", "Erneut bestätigt"),
                  T("compliance_finding", ("released", "recheck"), "superseded", "Neuere Fassung freigegeben")),
                 preconditions=(_LEGAL, "Zitate und Interpretationen tragen den Befund noch", "Angezeigte Anlässe sind aktuell")),
    GeneralEvent("compliance_rejection", "Zurückweisung eines Prüfbefunds", "compliance", "insurer", ("Zurückweisung mit Begründung speichern.",),
                 (T("compliance_finding", ("proposed", "released", "recheck"), "rejected"),), preconditions=(_LEGAL, _REASON)),
    GeneralEvent("agent_order", "Auftrag an den KI-Agenten", "compliance", "insurer",
                 ("Prüfauftrag oder Vorschrift für den Agenten vormerken.", "Ein wartender Auftrag zum selben Ziel wird nicht doppelt angelegt."),
                 (T("agent_order", ("none",), "waiting"),), preconditions=("Das eingestellte Modell hat die Prüffälle bestanden", "Prüfgegenstand und Vorschriften sind unverändert")),
    GeneralEvent("agent_run", "Lauf des KI-Agenten", "compliance", "insurer",
                 ("Je Prüfpunkt oder Vorschrift das selbst betriebene Modell befragen, ohne Kundendaten.", "Zitate wörtlich prüfen, nach einer Ablehnung einmal nachfragen.",
                  "Vorschläge mit Modell und Regelversion nur als Entwurf speichern.", "Jede Antwort mit Ergebnis und Aufwand festhalten."),
                 (T("agent_order", ("waiting",), "done", "Alle Fragen beantwortet"), T("agent_order", ("waiting",), "partial", "Antworten nicht verwertbar oder Grundlage geändert"),
                  T("agent_order", ("waiting",), "failed", "Mehrfach unterbrochen"), T("compliance_finding", ("none",), "proposed"),
                  T("compliance_finding", ("proposed",), "superseded", "Entwurf einer anderen Modellfassung ersetzt"), T("legal_interpretation", ("none",), "proposed")),
                 preconditions=("Modellserver ist erreichbar", "Freigabe bleibt Menschen vorbehalten")),
    GeneralEvent("model_check", "Messung eines Sprachmodells", "compliance", "insurer",
                 ("Alle Prüffälle stellen und mit den erwarteten Ergebnissen vergleichen.", "Kennzahlen, Fassungen und Entscheidung nach versionierter Regel speichern."),
                 (T("model_check", ("none",), "passed", "Grenzwerte erreicht"), T("model_check", ("none",), "failed", "Grenzwerte verfehlt"))),
    GeneralEvent("prediction_set_creation", "Fallsammlung für die Urteilsvorhersage", "compliance", "insurer",
                 ("Ausgang der Urteile nach festen Regeln aus dem Tenor bestimmen, unklare Fälle ausschließen und zählen.",
                  "Gleich viele Fälle je Ausgang mit genannten und weiteren Vorschriften unveränderlich festhalten."),
                 (T("prediction_set", ("none",), "stored"),), preconditions=("Geeignete Urteile zu jedem Ausgang sind gespeichert",)),
    GeneralEvent("model_prediction", "Urteilsvorhersage durch ein Sprachmodell", "compliance", "insurer",
                 ("Sachverhalt und Vorschriften vorlegen, nie Tenor, Leitsätze, Gründe oder Aktenzeichen.", "Jede Vorhersage sofort speichern. Ein abgebrochener Lauf geht weiter.",
                  "Trefferquote mit Unsicherheitsbereich neben die Vergleichswerte stellen.", "Über die Nutzung des Modells entscheidet der Lauf nicht."),
                 (T("model_prediction", ("none",), "open", "Modellserver nicht erreichbar oder Lauf abgebrochen"),
                  T("model_prediction", ("none", "open"), "better", "Beide Vergleichswerte belegbar übertroffen"), T("model_prediction", ("none", "open"), "not_better", "Vergleichswerte nicht belegbar übertroffen")),
                 preconditions=("Eine Fallsammlung zu den geltenden Regeln liegt vor",)),
    GeneralEvent("supervisory_report_draft", "Entwurf eines Aufsichtsberichts", "compliance", "insurer",
                 ("Kennzahlen aus den Fachbereichen zusammenführen.", "Entwurf mit Quellen und offenen Punkten speichern."),
                 (T("supervisory_report", ("none",), "draft"),), state="planned"),
    GeneralEvent("supervisory_report_approval", "Freigabe eines Aufsichtsberichts", "compliance", "insurer", ("Fachliche Freigabe speichern.",),
                 (T("supervisory_report", ("draft",), "approved"),), state="planned"),
)

if len({event.code for event in EVENTS}) != len(EVENTS):
    raise ValueError("Vorgänge benötigen eindeutige Kennungen.")
