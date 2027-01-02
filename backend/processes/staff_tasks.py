"""Aufgaben, an denen Mitarbeitende beteiligt sind, mit Prüfung auf Automatisierung und vorläufiger Rechtseinschätzung.

Welche Vorgänge Mitarbeitende auslösen, folgt aus den freigegebenen Routen. Jeder davon gehört genau zu einer Aufgabe oder steht in
``BY_RULE``, das prüft ``tests/test_mitarbeiterbeteiligung.py``. Die Einschätzungen sind Vorschläge und schalten nichts frei.
"""
from dataclasses import dataclass

VERSION, AS_OF = "mitarbeit-v39", "2027-01-02"
NOTICE = ("Vorläufige Einschätzung anhand der gespeicherten Rechtstexte, nicht juristisch geprüft. "
          "Verbindlich wird sie erst mit einem Befund, den die Rolle „legal“ freigibt.")
AREAS = {"application": "Angebot, Antrag und Abschluss", "customer": "Kunde und Datenschutz", "change": "Änderung am Vertrag", "term": "Laufzeit",
         "billing": "Rechnung, Zahlung und Mahnung", "termination": "Beendigung", "claim": "Schaden", "operation": "Dokumente und Prüflisten",
         "account": "Konten und Anmeldung", "experiment": "Experimente", "market": "Marktkatalog", "development": "Produktentwicklung", "compliance": "Recht und Aufsicht"}
ROLES = {"required": ("Nötig", "Ohne Mitarbeitende geht es nicht weiter."),
         "exception": ("Ausnahme", "Eine Regel erledigt den Normalfall, Mitarbeitende nur den Rest."),
         "channel": ("Ersatzweg", "Der Kunde erledigt es selbst. Mitarbeitende können es für ihn erfassen.")}
VERDICTS = {"automate": ("Automatisierbar", "Feste Regeln reichen aus."),
            "partly": ("Teilweise automatisierbar", "Eindeutige Fälle entscheidet eine Regel, den Rest ein Mensch."),
            "human": ("Bleibt beim Menschen", "Ermessen, Verantwortung oder Kontrolle verlangen eine Person."),
            "done": ("Läuft schon ohne", "Für den Kunden gibt es einen Weg ohne Mitarbeitende.")}
LEGAL = {"clear": ("Keine Hürde erkannt", "Es gelten nur die allgemeinen Anforderungen."),
         "conditions": ("Mit Auflagen", "Zulässig, wenn die genannten Bedingungen erfüllt sind."),
         "open": ("Rechtsfrage offen", "Vor der Umsetzung ist eine juristische Klärung nötig.")}

# Vorgänge, die auch nach einer internen Eingabe allein eine Regel auslöst.
BY_RULE = {
    **dict.fromkeys(("identity_proof_request", "identity_proof_expiry", "start_confirmation_request", "inquiry_closure", "application_refusal", "application_assessment",
                     "application_rejection", "contract_issue", "portal_invitation"), "Schritt des automatischen Abschlusses"),
    "refund_order": "Folge einer gebuchten Zahlung", "payment_default_cure": "Folge einer gebuchten Zahlung",
    "bank_entry_assignment": "Folge eines eingelesenen Kontoauszugs", "sanctions_list_update": "Läuft vor der ersten Zahlung des Tages von selbst",
    "sanctions_screening": "Läuft vor jeder Zahlung von selbst",
    **dict.fromkeys(("legal_source_update", "legal_decision_withdrawal"), "Läuft täglich von selbst, ein Start in der Webapp zieht den Abruf nur vor"),
    **dict.fromkeys(("market_fetch", "market_register_import"), "Läuft regelmäßig von selbst, ein Start in der Webapp zieht den Abruf nur vor"),
    "market_tariff_recognition": "Folge eines Abrufs mit neuem Inhalt",
    "customer_message": "Entsteht nur im Kundenportal, die Route ist gemeinsam",
}


@dataclass(frozen=True)
class Source:
    label: str
    href: str


_SCHUFA = Source("EuGH C-634/21, Rn. 43", "#/legal/entscheidungen/62021CJ0634")
_LOGIC = Source("EuGH C-203/22, Rn. 66", "#/legal/entscheidungen/62022CJ0203")
_MAGO = Source("BaFin-Rundschreiben 09/2025 (VA), Rn. 79 bis 81", "#/legal/aufsicht/bafin-rs-rundschreiben-09-25-va")
_ADM = Source("Leitlinien zu automatisierten Entscheidungen (WP 251)", "#/legal/aufsicht/edsa-automated-decision-making-and-profiling")


@dataclass(frozen=True)
class Principle:
    title: str
    text: str
    provisions: str
    sources: tuple[Source, ...] = ()


PRINCIPLES = (
    Principle("Nachteilige Entscheidungen brauchen einen Weg zu einer Person",
              "Trifft eine Regel allein eine Entscheidung mit rechtlicher Wirkung für den Kunden, ist das nur in drei Fällen erlaubt: Sie ist für den Vertrag "
              "erforderlich, gesetzlich zugelassen oder ausdrücklich eingewilligt. Beim Vertrag und bei der Einwilligung muss der Kunde eine Person einschalten, "
              "seinen Standpunkt darlegen und die Entscheidung anfechten können.", "Art. 22 DSGVO", (_SCHUFA,)),
    Principle("Volle Leistungen dürfen automatisch ergehen",
              "Für Leistungen aus einem Versicherungsvertrag gilt das Verbot nicht, wenn dem Begehren der betroffenen Person stattgegeben wird. "
              "Ablehnungen und Kürzungen deckt diese Ausnahme nicht.", "§ 37 BDSG"),
    Principle("Reines Abnicken zählt nicht als menschliche Entscheidung",
              "Wer prüft, muss alle Angaben sehen und das Ergebnis ändern können und dürfen. Eine Bestätigung ohne echten Einfluss bleibt rechtlich eine automatische Entscheidung.",
              "Art. 22 DSGVO", (_ADM,)),
    Principle("Automatische Abläufe müssen gesteuert und überwacht werden",
              "Die BaFin nennt Schadenentscheidungen und Bestandsverwaltung ausdrücklich. Nötig sind Dokumentation, Eingriffsmöglichkeiten, Prüfung vor und im Betrieb, "
              "regelmäßige unabhängige Bewertung und Information der Geschäftsleitung.", "§§ 23, 29 VAG", (_MAGO,)),
    Principle("Der Kunde muss die Regel nachvollziehen können",
              "Bei automatischen Entscheidungen im Sinne von Art. 22 DSGVO informiert der Versicherer vorab. Auf Anfrage erläutert er, welche Daten wie zum Ergebnis geführt haben.",
              "Art. 13, 15 DSGVO", (_LOGIC,)),
    Principle("KI ist eine eigene Frage",
              "Alle Vorschläge hier nutzen feste Regeln und, wenn nicht anders genannt, keine KI. Mit KI kommen KI-Kompetenz und Hinweise im direkten Kontakt hinzu. Als hochriskant nennt Anhang III "
              "der KI-Verordnung bei Versicherungen nur Risikobewertung und Preisbildung in Leben und Kranken, nicht die Haftpflicht.", "Art. 4, 6, 50 KI-Verordnung"),
)


@dataclass(frozen=True)
class Task:
    code: str
    area: str
    title: str
    events: tuple[str, ...]
    role: str
    verdict: str
    today: str      # Was Mitarbeitende heute tun und warum
    proposal: str   # Vorgeschlagene Regel
    stays: str      # Was bei Menschen bleibt
    legal: str
    legal_text: str
    provisions: str
    needs: tuple[str, ...] = ()  # Voraussetzungen der Umsetzung
    recommended: bool = False    # Als Nächstes sinnvoll

    def __post_init__(self):
        if self.area not in AREAS or self.role not in ROLES or self.verdict not in VERDICTS or self.legal not in LEGAL \
                or not all((self.code, self.title, self.events, self.today, self.proposal, self.stays, self.legal_text, self.provisions)):
            raise ValueError(f"Die Angaben zur Aufgabe {self.code} sind unvollständig.")


TASKS = (
    # Angebot, Antrag und Abschluss
    Task("application-entry", "application", "Angebote und Anträge für Kunden erfassen",
         ("premium_calculation", "offer_creation", "offer_acceptance", "application_submission", "application_withdrawal"), "channel", "done",
         "Mitarbeitende erfassen, was Kunden telefonisch oder per Post mitteilen.",
         "Keine weitere Automatisierung. Abschluss und Widerruf laufen öffentlich und im Portal ohne Mitarbeitende.",
         "Hilfe für Kunden, die den Online-Weg nicht nutzen.", "conditions",
         "Besteht ein Anlass zur Beratung, ist sie Pflicht und zu dokumentieren. Das gilt auch online. Der Widerruf muss in Textform ohne Begründung möglich sein.", "§§ 6, 8 VVG"),
    Task("identity-clarification", "application", "Unklare Kundenidentität und Altanträge klären", ("identity_resolution", "application_assignment"), "exception", "human",
         "Kunden weisen ihre Identität selbst mit einem Code nach. Mitarbeitende greifen nur ein, wenn das nicht gelingt oder ein alter Antrag keinen Kunden hat.",
         "Keine. Der Normalfall ist automatisiert.",
         "Der Eingriff selbst. Er ist der Weg zu einer Person, wenn eine Regel den Antrag ablehnt.", "conditions",
         "Die automatische Ablehnung eines Antrags fällt unter Art. 22 DSGVO. Der Kunde kann Einspruch einlegen, und eine unbeteiligte Person ist dafür zuständig. "
         "Diese Person prüft den Antrag erneut und entscheidet.", "Art. 13, 22 DSGVO"),
    # Kunde und Datenschutz
    Task("customer-data-entry", "customer", "Kundendaten für Kunden ändern", ("customer_change", "address_change", "mail_preference_change", "instant_decision_change"), "channel", "done",
         "Mitarbeitende erfassen Änderungen, die Kunden nicht selbst im Portal eintragen. Dazu gehört der Wunsch, keine Hinweise per E-Mail zu erhalten oder die Einwilligung in die Sofortbearbeitung zurückzunehmen.", "Keine weitere Automatisierung.", "Hilfe für Kunden ohne Portal.", "clear",
         "Berichtigungen sind unverzüglich auszuführen. Das Portal erfüllt das sofort.", "Art. 16 DSGVO"),
    Task("birth-date-correction", "customer", "Geburtsdatum berichtigen", ("birth_date_correction",), "exception", "human",
         "Kunden berichtigen ihr Geburtsdatum im Portal. Ändert sich der Beitrag nicht, gilt es sofort, sonst nach Nachweis und Zustimmung. Mitarbeitende entscheiden über auffällige Daten, "
         "eine zweite Berichtigung und Verträge, die mit dem richtigen Alter nicht möglich gewesen wären. Sie berichtigen auch für Kunden ohne Portal.",
         "Keine weitere. Der Normalfall ist automatisiert.",
         "Verträge, die mit dem richtigen Alter nicht zustande gekommen wären, Daten, die für eine andere Person sprechen, und Stichproben der Nachweise.", "conditions",
         "Der Kunde hat Anspruch auf unverzügliche Berichtigung. Wegen falscher Angaben beim Antrag darf keine Regel allein Rechte des Versicherers ausüben, "
         "denn das hängt vom Verschulden ab.", "Art. 16, 22 DSGVO; § 19 VVG"),
    Task("customer-merge", "customer", "Doppelte Kunden zusammenführen", ("customer_merge", "customer_merge_reversal"), "exception", "human",
         "Die App erkennt einen zweiten Datensatz mit gleichem Namen, Geburtsdatum und gleicher Anschrift und bietet dem Kunden im Portal einen Code per Post an. Damit führt er beide selbst zusammen. "
         "Mitarbeitende führen übrige Dubletten zusammen.",
         "Keine weitere. Der Normalfall ist automatisiert.",
         "Zusammenführung ohne Mitwirkung des Kunden und jede Rücknahme.", "conditions",
         "Eine falsche Zusammenführung legt Daten gegenüber Fremden offen. Ähnlichkeit allein darf deshalb nicht genügen.", "Art. 5, 32 DSGVO"),
    Task("disclosure", "customer", "Datenauskunft erstellen", ("customer_disclosure",), "exception", "human",
         "Angemeldete Kunden rufen ihre Auskunft im Portal mit einem zweiten Faktor sofort ab. Mitarbeitende sehen nur die Texte durch, die sie selbst geschrieben haben und die der Kunde noch nicht kennt. "
         "Sie erstellen Auskünfte auch für Kunden ohne Portal.",
         "Keine weitere. Der Normalfall ist automatisiert.",
         "Durchsicht von Freitexten, die Dritte nennen können, und Anfragen außerhalb des Portals.", "conditions",
         "Die Auskunft ist innerhalb eines Monats zu erteilen und darf Rechte anderer Personen nicht beeinträchtigen. Das Portalkonto belegt die Identität. "
         "Die Teilung ist zulässig, wenn der Rest rechtzeitig folgt.", "Art. 12, 15 DSGVO"),
    Task("erasure", "customer", "Löschersuchen und Löschlauf", ("erasure_request", "erasure_preview", "erasure_approval", "erasure_rejection"), "exception", "human",
         "Kunden stellen das Ersuchen im Portal. Läuft nichts mehr, nimmt eine Regel es an und bestätigt es sofort. Sonst entscheidet eine Person. Mitarbeitende erfassen Ersuchen, die anders eingehen. Der Löschlauf läuft einmal im Monat nach Regel, sichert vorher die Datenbanken und bricht über der Obergrenze ab, ohne zu löschen. "
         "Ein Admin prüft einen abgebrochenen Lauf und kann weiter von Hand einen Lauf erstellen und freigeben.",
         "Keine weitere. Der Normalfall ist automatisiert.",
         "Ersuchen bei laufenden Verträgen, offenen Ansprüchen oder Sperren. Freigabe neuer Löschregeln, auffälliger Mengen und des ersten Laufs nach einer Regeländerung.", "conditions",
         "Nicht mehr benötigte Daten sind unverzüglich zu löschen, eine fehlende Freigabe darf das nicht verzögern. Aufbewahrungspflichten und Rechtsansprüche gehen vor. "
         "Die Fristen der Demo sind noch nicht rechtlich geprüft.", "Art. 5, 17 DSGVO; § 35 BDSG", ("Geprüfte Löschfristen", "Grenze für auffällige Mengen")),
    Task("processing-restriction", "customer", "Verarbeitung einschränken", ("processing_restriction", "processing_release"), "exception", "partly",
         "Kunden verlangen die Einschränkung im Portal mit einem gesetzlichen Grund. Läuft nichts mehr, gilt sie sofort. Mitarbeitende klären die übrigen Fälle und heben Einschränkungen auf.",
         "Eine Einschränkung einzelner Daten auch bei laufendem Vertrag. Vor der Aufhebung unterrichtet die App den Kunden und wartet eine Frist ab.",
         "Klärung des Streits und Aufhebung.", "conditions",
         "Vor der Aufhebung ist der Kunde zu unterrichten. Heute erinnert die App nur mit dem Pflichtfeld für die Begründung daran.", "Art. 18 DSGVO"),
    Task("erasure-hold", "customer", "Löschsperre setzen und aufheben", ("erasure_hold_placement", "erasure_hold_release"), "required", "partly",
         "Ein offener Einspruch, ein laufendes Verfahren dazu und eine Klage gegen den Kunden sperren die Löschung schon von selbst. Mitarbeitende setzen die Sperre in allen anderen Fällen, etwa bei einem Verfahren gegen Dritte.", "Auch andere Verfahren sperren die Löschung von selbst und geben sie nach dem Abschluss frei.",
         "Sperren aus anderen Gründen.", "clear", "Daten dürfen bleiben, solange sie für Rechtsansprüche nötig sind. Die Sperre muss mit dem Grund enden.", "Art. 17 DSGVO", ("Weitere Verfahrensarten (Schritt 25, Teil 3)",)),
    Task("dispute-entry", "customer", "Einsprüche und Beschwerden für Kunden erfassen", ("dispute_filing", "dispute_supplement", "dispute_withdrawal"), "channel", "done",
         "Kunden legen Einspruch im Portal ein. Mitarbeitende erfassen, was per Brief, E-Mail oder Telefon eingeht, auch zu Anträgen ohne Kundenkonto.",
         "Keine weitere Automatisierung. Bestätigung, Frist, Zuständigkeit und Schutz vor Mahnung und Löschung entstehen nach Regel.", "Hilfe für Kunden ohne Portal.", "conditions",
         "Der Weg zu einer Person muss offen und einfach sein. Form und Verspätung dürfen den Eingang nicht verhindern.", "Art. 12, 22 DSGVO"),
    Task("dispute-handling", "customer", "Einsprüche bearbeiten und beantworten", ("dispute_assignment", "dispute_question", "dispute_interim_notice", "dispute_assessment", "dispute_decision", "invoice_waiver", "premium_adjustment_reversal"), "required", "human",
         "Eine Regel weist jeden Fall einer unbeteiligten Person zu, bei Kündigungen mit der Rolle „legal“. Diese Person beurteilt jeden Prüfpunkt, entscheidet und löst die Abhilfe aus. Tatsachen und Fundstellen stellt die App zusammen, Abhilfe und Antwort führt sie aus. Mitarbeitende können die Zuständigkeit ändern. Ist der angegriffene Punkt nachweislich erledigt, gibt eine Regel dem Einspruch sofort statt.",
         "Keine für die übrigen Entscheidungen. Ein KI-Modell kann später Belege vorschlagen.", "Die ganze Entscheidung.", "conditions",
         "Wer eine automatische Entscheidung anficht, hat Anspruch auf das Eingreifen einer Person. Diese muss das Ergebnis ändern können und dürfen.", "Art. 22 DSGVO"),
    Task("proceedings", "customer", "Verfahren vor Schlichtung, Aufsicht und Gericht führen",
         ("proceeding_opening", "proceeding_note", "proceeding_assignment", "proceeding_result", "proceeding_effect", "proceeding_implementation", "proceeding_appeal",
          "proceeding_cost", "deadline_entry", "deadline_confirmation", "deadline_completion", "deadline_cancellation", "proceeding_letter", "letter_reading", "proceeding_letter_check"), "required", "partly",
         "Mitarbeitende erfassen Verfahren, Schriftsätze, Fristen, Ergebnisse und Kosten. Eine zweite Person bestätigt jede Frist. Im Text eines Schreibens findet eine Regel jede mögliche Frist, bei erfundenen Schreiben benennt sie auf Wunsch eine KI. Mitarbeitende tragen jede ein oder verwerfen sie. Zuständigkeit, Schutz des Kunden, Reserve und Erinnerungen folgen Regeln. Ein rechtskräftiges Urteil mit festem Betrag zu einem Teilschaden setzt eine Regel um und schlägt die Zahlung vor.",
         "Schreiben aus PDF und Papier einlesen, damit niemand den Text eingeben muss. Zwei Personen bestätigen jede Frist weiter.",
         "Prozessführung, Bewertung, Fristbestätigung und jede Umsetzung eines Ergebnisses.", "conditions",
         "Eine versäumte Frist lässt sich nur unter engen Voraussetzungen heilen. Eine Erkennung darf die Kontrolle durch Menschen deshalb nicht ersetzen.", "§§ 214, 215 VVG"),
    Task("mailbox", "customer", "Nachrichten der Kunden beantworten", ("insurer_message", "conversation_note", "conversation_assignment", "conversation_closure", "conversation_review", "message_triage"), "required", "partly",
         "Mitarbeitende beantworten jedes Anliegen. Zuständigkeit und Frist vergibt eine Regel. Sie markiert mögliche Kündigungen, Widerrufe und Einsprüche als eilig, und eine Person ordnet diese vor der Antwort ein. Bei erfundenen Nachrichten ergänzt auf Wunsch eine KI Hinweise und beantwortet einfache Fragen.",
         "Die KI liest jede Nachricht beim Eingang, sobald sie echte Nachrichten verarbeiten darf. Das Portal bietet beim Schreiben passende Funktionen an, etwa Kündigung, Widerruf oder Umzug.",
         "Eilige Anliegen, Beschwerden, Einzelfälle und jede Frage nach der Deckung.", "conditions",
         "Eine Kündigung per Nachricht kann schon mit dem Zugang wirken. Eine Regel darf sie nicht mit einem Verweis auf das Formular abtun. "
         "Antwortet eine KI direkt, muss der Kunde das erkennen können.", "§ 130 BGB; Art. 50 KI-Verordnung"),
    # Änderung am Vertrag
    Task("contract-change-entry", "change", "Vertragsänderungen für Kunden erfassen",
         ("household_change", "tariff_change", "payment_frequency_change", "mandate_grant", "mandate_revocation"), "channel", "done",
         "Mitarbeitende erfassen Änderungen, die Kunden nicht selbst im Portal vornehmen.", "Keine weitere Automatisierung.", "Hilfe und Beratung.", "conditions",
         "Während der Laufzeit besteht eine Beratungspflicht, wenn ein Anlass erkennbar ist. Vor einem Tarifwechsel mit weniger Schutz sollte das Portal darauf hinweisen.", "§ 6 VVG"),
    Task("holder-change", "change", "Vertrag auf eine andere Person übertragen",
         ("policyholder_change", "policy_transfer_decision"), "exception", "partly",
         "Der Versicherungsnehmer lädt im Portal ein, die neue Person stimmt nach Unterlagen und Beitrag zu, der Tageslauf führt den Wechsel aus. "
         "Mitarbeitende entscheiden nur Fälle mit ähnlichem Kunden, verlangte Prüfungen und Abweichungen bei der Ausführung.",
         "Keine weitere Automatisierung. Der interne Wechsel bleibt als Ersatzweg.",
         "Eingriff, wenn die Regel den neuen Kunden ablehnt oder die Identität unklar ist.", "conditions",
         "Bisheriger Kunde, neuer Kunde und Versicherer müssen zustimmen. Ob der neue Kunde wie bei einem Abschluss Unterlagen und Widerrufsrecht erhält, ist zu klären. "
         "Eine Ablehnung fällt unter Art. 22 DSGVO.", "§§ 311, 415 BGB; §§ 7, 8 VVG; Art. 22 DSGVO"),
    Task("death", "change", "Todesfall bearbeiten",
         ("policyholder_death", "policyholder_death_continuation", "policyholder_death_retraction", "death_report_dismissal",
          "death_report_confirmation"), "required", "partly",
         "Angehörige melden online und laden die Urkunde hoch, Mahnungen und Lastschriften ruhen sofort. Mitarbeitende prüfen die Meldung, "
         "erfassen den Todesfall oder weisen sie zurück, führen Verträge fort und nehmen falsche Erfassungen zurück.",
         "Keine weitere Automatisierung ohne verlässlichen Nachweis des Todes.",
         "Prüfung der Urkunde und des Ansprechpartners, Fortführung und Rücknahme.", "open",
         "Eine falsche Meldung beendet den Schutz eines lebenden Kunden, eine ungeprüfte Meldung darf das nicht auslösen. Zu klären sind der Nachweis der Erben und "
         "der Zeitpunkt, bis zu dem der Beitrag zusteht. Das Erbrecht fehlt noch in der Rechtsdatenbank.", "§ 80 VVG; Art. 5, 22 DSGVO", ("Erbrecht in die Rechtsdatenbank aufnehmen",)),
    Task("premium-adjustment", "change", "Beiträge im Bestand anpassen", ("adjustment_preview", "adjustment_approval", "adjustment_rejection"), "required", "human",
         "Mitarbeitende erstellen eine Vorschau. Zwei Personen der Geschäftsleitung stimmen zu. Die Anpassung selbst führt der Tageslauf aus.", "Nur die Vorschau kann regelmäßig von selbst entstehen.",
         "Entscheidung, ob und wie stark der Bestand angepasst wird.", "conditions",
         "Die Entscheidung betrifft alle Verträge und gehört zur Leitung und Risikosteuerung. Der Kunde muss mindestens einen Monat vorher informiert werden und darf kündigen. "
         "Die Anpassungsklausel selbst muss der Inhaltskontrolle standhalten.", "§ 40 VVG; § 307 BGB; §§ 23, 26 VAG"),
    # Zahlung
    Task("payment-entry", "billing", "Kontoauszüge einlesen und unklare Umsätze klären",
         ("payment_receipt", "payment_reversal", "bank_statement_import", "bank_entry_resolution", "bank_entry_return"), "exception", "partly",
         "Eine Person liest den Kontoauszug ein. Eine Regel bucht eindeutige Zahlungen und Rücklastschriften und fragt bei einem unklaren Eingang höchstens einen möglichen Zahler. "
         "Den Rest ordnen Mitarbeitende zu oder überweisen ihn zurück.",
         "Eine Bankanbindung holt den Auszug täglich selbst.",
         "Umsätze ohne eindeutige Zuordnung.", "clear",
         "Buchen ist keine Entscheidung über den Kunden. Fehler wirken aber auf Mahnung und Kündigung, deshalb braucht die Zuordnung Kontrollen.", "§ 38 VVG; § 29 VAG",
         ("Beschluss über eine echte Bankanbindung",)),
    Task("bank-deviations", "billing", "Abweichungen zwischen Bank und Buchung klären", ("bank_deviation_clearance",), "exception", "human",
         "Der Tageslauf vergleicht Bank und Buchung. Mitarbeitende klären, was nicht zusammenpasst.", "Keine weitere Automatisierung.",
         "Ursache finden, richtig buchen oder die Abweichung begründen.", "clear",
         "Der Vergleich ist selbst eine Kontrolle der automatischen Buchungen. Ihr Ergebnis muss jemand ansehen.", "§ 29 VAG"),
    Task("credit-payout", "billing", "Guthaben auszahlen", ("payment_payout",), "exception", "partly",
         "Der Tageslauf zahlt jedes Guthaben auf das Mandatskonto oder ein im Portal genanntes Konto aus, nach Vertragsende sofort und im laufenden Vertrag nach 30 Tagen ohne Bewegung. Mitarbeitende zahlen nur im Einzelfall aus.",
         "Kunden ohne Portal nennen ihr Konto auf einem vorbereiteten Rückschreiben.",
         "Guthaben ohne Konto und nach einem Todesfall.", "clear",
         "Der Kunde erhält, was ihm zusteht. Endet der Vertrag vorzeitig, darf der Versicherer nur den Beitrag bis zum Ende behalten.", "§ 39 VVG; § 29 VAG"),
    Task("recoveries", "billing", "Offene Forderungen gerichtlich geltend machen",
         ("recovery_proposal", "recovery_approval", "recovery_rejection", "recovery_withdrawal", "recovery_filing", "claim_reclaim_waiver"), "required", "partly",
         "Eine Regel schlägt Mahnbescheide über Beiträge nach Betrag und Alter vor. Klagen schlägt eine Person vor. Eine Person mit der Rolle „legal“ gibt frei, und die Einreichung geschieht außerhalb der App. Vor der Verjährung warnt der Arbeitskorb.",
         "Vordrucke werden ausgefüllt vorbereitet.",
         "Freigabe, Wahl des Gerichts, Einreichung und jede Prozesshandlung.", "conditions",
         "Eine Klage gegen einen Kunden wirkt erheblich. Vollständig automatisiert dürfte über sie nicht entschieden werden. Das Gericht am Wohnsitz ist ausschließlich zuständig, die Verjährung prüft ein Mensch.",
         "§ 215 VVG; Art. 22 DSGVO; §§ 195, 199 BGB"),
    Task("dunning-hold", "billing", "Mahnsperre setzen und aufheben", ("dunning_hold_placement", "dunning_hold_release"), "required", "partly",
         "Ein Einspruch gegen eine Rechnung oder Mahnung hält das Mahnverfahren von selbst an. Bis 30 Tage und einmal in zwölf Monaten sagt eine Regel den Aufschub im Portal zu, die Sperre endet von selbst. Mitarbeitende entscheiden alle anderen Bitten und sperren im Einzelfall.", "Keine weitere Automatisierung.",
         "Längere oder wiederholte Aufschübe und Sperren im Einzelfall.", "clear", "Die Sperre begünstigt den Kunden. Nach ihrem Ende braucht eine Kündigung wieder eine wirksame Frist.", "§ 38 VVG"),
    # Beendigung
    Task("cancellation-entry", "termination", "Kündigungen für Kunden erfassen", ("customer_cancellation", "special_cancellation", "customer_after_claim", "cancellation_withdrawal"), "channel", "done",
         "Mitarbeitende erfassen Kündigungen, die nicht über das Portal kommen, und nehmen Kündigungen des Versicherers zurück.",
         "Keine weitere Automatisierung.", "Briefe und Nachrichten erkennen und erfassen, Rücknahme einer Kündigung des Versicherers.", "conditions",
         "Für Briefe zählt der Tag des Zugangs, nicht der Tag der Erfassung.", "§§ 11, 40, 111 VVG; § 130 BGB"),
    Task("default-termination", "termination", "Wegen Zahlungsverzugs kündigen oder zurücktreten", ("payment_default", "first_premium_rescission", "termination_proposal_rejection"), "required", "partly",
         "Der Tageslauf mahnt und schlägt die Kündigung vor, beim ersten Beitrag den Rücktritt. Mitarbeitende kündigen, treten zurück oder lehnen den Vorschlag ab.",
         "Der Tageslauf kündigt selbst, wenn Mahnung, Zustellung, Frist und Rückstand vollständig belegt sind und keine Sperre, kein Einspruch und kein offenes Anliegen besteht. "
         "Der Kunde kann eine Person einschalten, und seine Zahlung innerhalb eines Monats hebt die Kündigung auf.",
         "Fälle mit Zweifeln und jede Prüfung auf Wunsch des Kunden.", "open",
         "Die Voraussetzungen der Kündigung lassen sich berechnen. Sie benachteiligt den Kunden aber erheblich, und § 37 BDSG hilft nicht. "
         "Offen ist, ob eine Kündigung ohne Mensch für die Erfüllung des Vertrags erforderlich ist.",
         "§§ 37, 38 VVG; Art. 22 DSGVO; § 37 BDSG", ("Freigegebener Befund zu Art. 22 DSGVO", "Echter Zustellnachweis der Post", "Entscheidung über Einsprüche (Schritt 23)")),
    Task("discretionary-termination", "termination", "Ordentlich oder nach einem Schaden kündigen", ("insurer_ordinary", "insurer_after_claim"), "required", "human",
         "Mitarbeitende entscheiden im Einzelfall, ob der Versicherer kündigt. Spricht eine Regel gegen die Verlängerung, legt der Tageslauf den Grund rechtzeitig vor. Entscheidet niemand, verlängert sich der Vertrag.",
         "Höchstens Hinweise auf Fristen und auf Gründe gegen die Verlängerung. Kein Vorschlag, wen der Versicherer nach Schäden kündigen soll.",
         "Die ganze Entscheidung.", "conditions",
         "Es gibt keinen festen Tatbestand, der die Kündigung vorgibt. Eine Regel, die Kunden nach ihrem Schadenverlauf auswählt, wäre Profiling mit erheblicher Wirkung.", "§§ 11, 111 VVG; Art. 22 DSGVO"),
    Task("duty-of-disclosure", "termination", "Über falsche Angaben und Gefahrerhöhungen entscheiden",
         ("disclosure_case_opening", "disclosure_answer", "disclosure_decision", "disclosure_dispatch", "disclosure_rescission", "disclosure_contest", "disclosure_termination",
          "risk_increase_termination", "disclosure_adjustment"), "required", "partly",
         "Mitarbeitende halten fest, wovon das Unternehmen erfahren hat, und bewerten das Verschulden. Eine Regel prüft Fristen, Beitrag und Annahme, hört den Kunden an, nennt die zulässigen Folgen und schreibt die Briefe.",
         "Umstände aus Nachrichten und Schadenmeldungen als Hinweis vorlegen.", "Verschulden bewerten, Folge wählen und Briefe nach § 19 VVG unterschreiben.", "conditions",
         "Vorsatz, grobe Fahrlässigkeit und Arglist lassen sich nicht berechnen. Die Folgen wirken gegen den Kunden.", "§§ 19 bis 27 VVG; § 123 BGB; Art. 22 DSGVO"),
    Task("risk-end-entry", "termination", "Wegfall des Risikos für Kunden erfassen", ("risk_lapsed", "double_insurance", "customer_after_disclosure"), "channel", "done",
         "Mitarbeitende erfassen Meldungen, die nicht über das Portal kommen. Über das Vertragsende entscheidet eine Regel.", "Keine weitere Automatisierung.",
         "Aufnahme am Telefon und per Post.", "clear", "Das Gesetz knüpft das Ende an die Kenntnis des Versicherers oder das Verlangen des Kunden.", "§§ 19, 25, 79, 80 VVG"),
    # Schaden
    Task("claim-entry", "claim", "Schäden für Kunden melden und ergänzen", ("claim_report", "claim_item_report", "claim_supplement", "claim_advance_request", "claim_dialogue_answer", "claim_dialogue_completion", "file_upload"), "channel", "done",
         "Mitarbeitende erfassen Meldungen und Unterlagen, die nicht über das Portal kommen.", "Keine weitere Automatisierung.", "Aufnahme am Telefon und per Post.", "clear",
         "Der Kunde muss einen Schaden unverzüglich anzeigen. Jeder Weg sollte offen bleiben.", "§§ 30, 31 VVG"),
    Task("claim-review", "claim", "Schäden prüfen und zuordnen", ("claim_review", "claim_reassignment", "claim_coverage_assignment", "claim_note", "claim_analysis", "claim_analysis_review", "claim_hint_review"), "required", "partly",
         "Mitarbeitende nehmen jeden Schaden in Prüfung, den die Regel für kleine Schäden nicht zusagt, berichtigen die Zuordnung und halten Notizen fest. Ob Schutz bestand, prüft schon eine Regel. Eindeutige Fälle ordnet sie nach dem Schadendialog auch einer Leistung zu, unklare bestätigt eine Person. Bei erfundenen Schäden schlägt auf Wunsch eine KI Merkmale und Deckung vor, die Person prüft jeden Vorschlag. Auffälligkeiten, etwa dieselbe Rechnung in zwei Schäden, meldet eine Regel, die Person klärt sie.",
         "Eine Regel verteilt neue Schäden, prüft auf fehlende Angaben und fragt sie im Postfach nach. Die Auswertung mit KI beginnt mit der Meldung, sobald sie echte Schäden verarbeiten darf.",
         "Bewertung des Hergangs und Änderung der Zuordnung.", "conditions",
         "Personenschäden enthalten Gesundheitsdaten. "
         "Für die Auswertung echter Schäden mit KI fehlen ein eigener Rechner, die Information des Kunden und für Gesundheitsdaten die Rechtsgrundlage.", "§§ 14, 31 VVG; Art. 9 DSGVO; Art. 4 KI-Verordnung", ("Entscheidung E36 zu Gesundheitsdaten",)),
    Task("claim-decision", "claim", "Über Schäden entscheiden", ("claim_decision",), "required", "partly",
         "Eine Regel prüft kleine Sachschäden mit bestätigter und belegter Forderung. Ist sie freigegeben, sagt sie bis 500 € voll zu, vorher rechnet sie nur mit. Alles andere entscheiden Mitarbeitende je Teilschaden, mit aufbereitetem Fall und vorgeschlagenen Begründungen.",
         "Die Regel auch für höhere Beträge und weitere Schadenarten nutzen, wenn die Stichproben gut ausfallen. Belege werden dann maschinell gelesen.",
         "Jede Ablehnung und Kürzung, Personenschäden, hohe Beträge, Zweifel und eine Stichprobe der automatischen Fälle.", "conditions",
         "Volle Leistungen darf eine Regel zusprechen. Ablehnungen und Kürzungen nicht ohne Weiteres, Kürzungen hängen zudem vom Verschulden ab. "
         "In der Haftpflicht ist auch der Geschädigte betroffen. Ob § 37 BDSG ihm gegenüber gilt, ist zu prüfen.",
         "§ 37 BDSG; Art. 9, 22 DSGVO; §§ 14, 28 VVG; §§ 23, 29 VAG", ("Freigabe der Regel mit Folgenabschätzung", "Ergebnisse der Stichproben", "Maschinelle Prüfung der Belege")),
    Task("claim-advance", "claim", "Über Abschläge entscheiden", ("claim_advance_decision",), "required", "partly",
         "Ob der Kunde schon einen Abschlag verlangen kann, prüft eine Regel. Mitarbeitende schätzen den Mindestbetrag oder lehnen mit gesetzlichem Grund ab.",
         "Bei Sachschäden mit bestehendem Schutz und belegtem Mindestbetrag gewährt eine Regel den Abschlag.",
         "Jede Ablehnung und jeder Fall ohne belegten Mindestbetrag.", "conditions",
         "Ein Abschlag begünstigt den Kunden. Eine Ablehnung stellt fest, dass der Kunde die Verzögerung verschuldet hat oder kein Mindestbetrag feststeht. Beides ist eine Bewertung im Einzelfall.",
         "§ 14 VVG; Art. 22 DSGVO", ("Prüfung der Belege",)),
    Task("claim-defence", "claim", "Klagen gegen Kunden aufnehmen und abwehren", ("claim_defence",), "required", "partly",
         "Mitarbeitende erfassen eine Klage gegen den Kunden zu versicherten Teilschäden. Zuständigkeit ohne Interessenkonflikt, Reserve und Schreiben an den Kunden folgen Regeln. Fristen, Ergebnis und Umsetzung laufen wie bei anderen Verfahren.",
         "Vom Kunden hochgeladene Klagen erkennen und zur Aufnahme vorschlagen.", "Prozessführung, Anerkenntnis, Vergleich und jede Leistung.", "conditions",
         "Der Versicherer schuldet Prüfung, Abwehr und Freistellung. Nach bindender Feststellung bleiben zwei Wochen für die Freistellung. Interessen des Kunden und des Versicherers können sich widersprechen.",
         "§§ 100, 101, 106, 111 VVG"),
    Task("health-records", "claim", "Gesundheitsakten führen",
         ("health_staff_admission", "health_case_opening", "health_entry", "health_member_change", "health_consent_record", "health_consent_withdrawal", "health_document"), "required", "partly",
         "Die Geschäftsleitung lässt Personen zu. Zuständige pflegen Angaben, Einwilligungen und Unterlagen. Die App prüft jeden Zugriff, protokolliert ihn und weist Unterlagen ohne gültige Einwilligung ab.",
         "Keine weitere Automatisierung. Eine KI liest diese Akten nicht.", "Zulassen, lesen und bewerten.", "conditions",
         "Gesundheitsdaten darf nur verarbeiten, wer sie für den Schaden braucht. Eine automatische Entscheidung über Personenschäden ist ausgeschlossen (E36).", "Art. 9, 22, 32 DSGVO; § 22 BDSG; § 213 VVG"),
    Task("annuities", "claim", "Renten festsetzen und prüfen",
         ("annuity_proposal", "annuity_change", "annuity_reserve", "annuity_decision", "annuity_review"), "required", "partly",
         "Eine Person setzt die Rente fest, die Versicherungsmathematik bestätigt die Rückstellung, eine dritte gibt frei. Fällige Raten zahlt der Tageslauf, er meldet auch fällige Prüfungen.",
         "Lebensnachweise automatisch anfordern.", "Festsetzen, ändern, beenden und einmal im Jahr prüfen.", "conditions",
         "Höhe und Dauer folgen aus einer Wertung im Einzelfall. Die Raten folgen dann einem festen Plan.", "§ 843 BGB; § 31 VAG; § 341g HGB; Art. 22 DSGVO"),
    Task("recourse", "claim", "Rückgriff bei Dritten prüfen", ("claim_party_report", "recourse_demand", "recourse_drop", "recourse_answer", "recourse_receipt"), "exception", "partly",
         "Eine Regel prüft nach jeder Zahlung, ob ein Dritter mithaftet, und fordert mit Freigabe geklärte Beträge von Unternehmen und Versicherern. Alle anderen Fälle entscheidet eine Person mit der Rolle legal.",
         "Eingänge aus den Bankumsätzen zuordnen und Forderungen zwischen Versicherern elektronisch austauschen.", "Forderungen an Privatpersonen, Streit, Verzicht und Klage.", "conditions",
         "Ob und wie weit jemand haftet, ist eine Wertung. Angehörige des Haushalts sind ausgeschlossen, und der Kunde darf keinen Nachteil haben.", "§ 86 VVG; Art. 14, 22 DSGVO"),
    Task("claim-hint-control", "claim", "Fehlalarme der Auffälligkeiten beurteilen", ("claim_hint_switch",), "exception", "partly",
         "Die App zählt jede Prüfung ohne Bezug zur Person und meldet Tatsachen, die fast nur harmlose Treffer liefern.", "Keine weitere Automatisierung.",
         "Die Geschäftsleitung schaltet eine Tatsache ab, wieder ein oder behält sie bei.", "clear",
         "Die Regel darf sich nicht selbst lockern. Viele Fehlalarme belasten ehrliche Kunden.", "§ 23 VAG; Art. 5, 22 DSGVO"),
    Task("experts", "claim", "Sachverständige einsetzen", ("expert_admission", "expert_ending", "expert_commissioning", "expert_result", "expert_invoice"), "exception", "partly",
         "Die Geschäftsleitung lässt Stellen zu. Eine Regel wählt die Stelle, begrenzt den Inhalt des Auftrags und zahlt passende Rechnungen. Eine Person beauftragt und würdigt das Gutachten.",
         "Aufträge auf einem gesicherten Weg versenden und Gutachten dort empfangen.", "Zulassung und Würdigung des Gutachtens.", "conditions",
         "Ein Gutachten ersetzt die Entscheidung nicht. Wer zugelassen ist, verantwortet die Geschäftsleitung.", "§§ 23, 32 VAG; Art. 5, 28 DSGVO"),
    Task("claim-payment", "claim", "Schadenzahlungen vorschlagen und freigeben", ("claim_payment_proposal", "claim_payment_approval", "claim_payment_rejection"), "required", "partly",
         "Nennt die entscheidende Person den Empfänger, entsteht der Vorschlag mit der Entscheidung, sonst schlägt eine Person die Zahlung vor. Eine zweite gibt sie frei. So legt es Entscheidung E8 fest. Nur bei Zusagen der freigegebenen Regel für kleine Schäden entfallen beide Schritte (E37).",
         "Mit höheren Grenzen der Regel für kleine Schäden sinkt auch die Zahl der Freigaben.",
         "Freigabe aller übrigen Zahlungen.", "conditions",
         "Kein geprüftes Gesetz verlangt zwei Personen je Schadenzahlung. Gefordert sind ein wirksames Kontrollsystem und getrennte Zuständigkeiten. "
         "Das Vier-Augen-Prinzip der Aufsicht betrifft wesentliche Entscheidungen der Leitung.", "§ 14 VVG; §§ 23, 29 VAG", ("Freigabe der Regel für kleine Schäden", "Konto des Empfängers erfassen"), True),
    Task("claim-repayment", "claim", "Rückzahlungen zu Schäden buchen", ("claim_repayment",), "exception", "partly",
         "Nennt der Zahler die Schadennummer, bucht eine Regel die Rückzahlung aus dem Kontoauszug. Alles andere tragen Mitarbeitende ein.", "Rückzahlungen werden auch am bekannten Konto erkannt.",
         "Unklare Eingänge und die Entscheidung, etwas zurückzufordern.",
         "clear", "Buchen ist keine Entscheidung über den Kunden, die Rückforderung schon.", "§ 29 VAG"),
    # Dokumente und Prüflisten
    Task("delivery-exceptions", "operation", "Gescheiterten Versand klären", ("delivery_retry", "delivery_closure", "mail_return"), "exception", "partly",
         "Der Tageslauf versendet, wiederholt und gibt einen gescheiterten Auftrag nach drei Tagen einmal per Post neu frei. Mitarbeitende geben gescheiterte Schreiben erneut frei oder schließen sie. Unzustellbare E-Mails tragen sie ein, solange kein Mailserver sie meldet.",
         "Der Mailserver meldet unzustellbare E-Mails selbst. Eine geänderte Anschrift löst einen neuen Versuch aus. Das Portal bittet den Kunden, seine Anschrift zu bestätigen.",
         "Suche nach der Anschrift und Abschluss ohne Zustellung.", "conditions",
         "Kündigungen und Mahnfristen wirken erst mit dem Zugang. Ein geschlossener Versand darf keine Frist auslösen.", "§ 130 BGB; § 38 VVG"),
    Task("event-reviews", "operation", "Prüfliste abarbeiten", ("event_review_closure",), "exception", "partly",
         "Eine Regel wertet jedes Vertragsereignis aus, erzeugt fehlende Dokumente nach, soweit die Angaben reichen, und schließt diese Einträge. Unklare Fälle schließen Mitarbeitende mit Begründung ab.",
         "Keine weitere Automatisierung.", "Importe, unbekannte Ereignisse und entfallene Kundenänderungen.", "clear",
         "Der Abschluss ändert den Vertrag nicht. Die Liste ist selbst eine Kontrolle der automatischen Abläufe und sollte bleiben.", "§§ 23, 29 VAG"),
    # Konten
    Task("staff-accounts", "account", "Konten und Rechte verwalten", ("personnel_import", "account_creation", "account_role_change", "account_right_request", "account_right_grant", "account_disabling", "account_enabling", "password_reset", "second_factor_reset_request", "second_factor_reset"), "required", "human",
         "Aus der Personaldatei legt eine Regel Konten mit der Rolle internal an und sperrt sie am Austrittstag. Admins vergeben besondere Rechte für 365 Tage, möglichst zu zweit, setzen Passwörter und verlorene zweite Faktoren zurück und übergeben neue Zugänge. Kunden richten ihren Zugang selbst ein.",
         "Ein Anmeldedienst übernimmt Passwörter und liefert die Personaldatei selbst.", "Vergabe von Rollen.", "conditions",
         "Zugriffe sind auf das nötige Maß zu beschränken und zu verwalten. Wer Rechte erhält, bleibt eine verantwortete Entscheidung.", "Art. 9 DORA; Art. 32 DSGVO", ("Anmeldedienst für den öffentlichen Betrieb",)),
    # Experimente
    Task("experiments", "experiment", "Experimente freigeben und auswerten",
         ("element_catalogue_release", "experiment_registration", "experiment_approval", "experiment_kind_approval", "experiment_kind_revocation", "experiment_start", "experiment_shutdown", "experiment_evaluation"), "required", "human",
         "Mitarbeitende legen Experimente fest. Zwei Personen geben jedes frei oder einmal eine Testart, innerhalb derer eine Regel startet und abbricht. Zuteilung, Ende, Auswertung vor der Löschung und Löschung laufen nach Regeln.",
         "Die Auswertung entsteht mit dem Ende von selbst.", "Hypothese, Freigabe, Abschaltung und Folgerungen.", "open",
         "Offen sind Rechtsgrundlage, Folgenabschätzung, Information der Kunden und die Frage, ob die Messung im Browser eine Einwilligung braucht (§ 25 TDDDG). Das Gesetz fehlt in der Rechtsdatenbank.",
         "Art. 6, 21 und 35 DSGVO", ("Rechtsprüfung E25",)),
    # Markt
    Task("market-catalog", "market", "Marktprodukte erfassen und Quellen prüfen", ("market_source_registration", "market_source_review", "market_capture", "market_provider_import", "market_page_registration", "market_page_check",
                                                                                              "market_place_registration", "market_tariff_decision", "market_provider_link"), "required", "partly",
         "Versichererverzeichnis und Seiten freigegebener Quellen ruft der Server ab, markiert neuen Text und schlägt erkannte Tarife vor. Über Vorschläge entscheiden Mitarbeitende, bis 200 geprüfte höchstens 2 Prozent Fehler zeigen, danach übernimmt eine Regel eindeutige. Sie bestätigen Angaben und prüfen neuen Text. Die Rolle legal entscheidet, ob eine Quelle abgerufen werden darf.",
         "Feste Regeln schlagen Tarife, Leistungen und Textstellen vor. Später liest ein Modell auch Fließtext und Dokumente, eine Person prüft gegen.", "Freigabe jeder Quelle und Prüfung der Angaben.", "open",
         "Offen sind Schutz von Datenbanken, Vorbehalte gegen Text und Data Mining (§§ 44b, 87a UrhG) und Nutzungsbedingungen je Quelle. Das Urheberrecht fehlt in der Rechtsdatenbank.",
         "§ 23 VAG", ("Rechtsprüfung je Quelle", "Urheberrechtsgesetz in die Rechtsdatenbank aufnehmen")),
    # Produktentwicklung
    Task("product-development", "development", "Leistungsideen und Preise auswerten",
         ("claim_sample_creation", "benefit_idea", "benefit_simulation", "tariff_sample_creation", "benefit_price_estimation"), "required", "human",
         "Mitarbeitende beschreiben Leistungsideen. Nach neuen Schäden, Regeln oder Produktversionen rechnet der Tageslauf sie neu. Alle Rechnungen folgen festen Regeln und nutzen nur erzeugte Schäden und künstliche Tarife.",
         "Auswertungen auch mit gemeldeten Schäden, sobald E27 geklärt ist.", "Ideen, Deutung der Ergebnisse und jede Entscheidung über ein Produkt.", "open",
         "Mit erzeugten Daten gibt es keine Hürde. Ob gemeldete Schäden für die Produktentwicklung verwendet werden dürfen, ist offen (E27).", "Art. 5, 6 DSGVO; § 23 VAG", ("Rechtsprüfung E27", "Freigegebene Quelle für Beiträge")),
    # Recht
    Task("legal-review", "compliance", "Recht auslegen und Prozesse prüfen",
         ("compliance_assessment", "legal_fetch_rate_change", "position_classification", "position_classification_release", "legal_interpretation_proposal", "legal_interpretation_release",
          "legal_interpretation_rejection", "process_draft", "compliance_review", "compliance_finding_proposal", "compliance_approval", "compliance_rejection", "agent_order",
          "legal_opinion_release", "legal_opinion_rejection"), "required", "partly",
         "Mitarbeitende ordnen Texte ein, legen Prüfaufträge an und geben Befunde und Gutachten frei. Rechtsquellen ruft der Server selbst ab, die Abfragerate je Quelle lässt sich ändern.",
         "Der KI-Agent erstellt Entwürfe zu neuen Urteilen und geänderten Vorschriften ohne einzelnen Auftrag, sobald ein geprüftes Modell verfügbar ist.",
         "Jede Freigabe.", "conditions",
         "Beratung und Überwachung gehören zur Compliance-Funktion und lassen sich nicht an ein Modell abgeben. Die Zitatprüfung ersetzt keine rechtliche Bewertung.", "§ 29 VAG; Art. 4 KI-Verordnung",
         ("Modell auswählen und messen (E10d)",)),
    Task("reason-catalog", "compliance", "Begründungskatalog pflegen",
         ("decision_reason_proposal", "decision_reason_release", "decision_reason_rejection", "decision_reason_retirement", "reason_gap_dismissal"), "required", "partly",
         "Mitarbeitende schlagen Begründungen vor, wenn im Katalog keine passt. Die Rolle legal gibt sie frei. Aufbereitung und passende Vorschläge je Fall entstehen nach Regeln.",
         "Eine KI fasst ähnliche Freitexte zusammen und entwirft daraus einen Vorschlag.", "Jede Freigabe.", "conditions",
         "Der Text begründet Entscheidungen gegenüber Kunden. Ein Freitext kann Angaben zu Personen enthalten und wird deshalb nie automatisch zur Vorlage.",
         "§§ 23, 29 VAG; Art. 5 DSGVO", ("Schritt 45",)),
    Task("automation-oversight", "compliance", "Automatische Abläufe beaufsichtigen",
         ("automation_owner_assignment", "automation_pause", "automation_resume", "automation_rule_release", "automation_sample_review"), "required", "human",
         "Die Geschäftsleitung benennt je Ablauf eine verantwortliche Person und eine Vertretung. Diese halten ihn bei Bedarf an und geben neue Regeln nach einem Test frei. Mitarbeitende prüfen Stichproben. "
         "Stichproben und Monatsbericht entstehen nach Regeln.",
         "Keine. Kennzahlen, Auswahl der Fälle und Bericht entstehen schon ohne Mitarbeitende.", "Benennung, Eingriff, Freigabe und Beurteilung der Stichproben.", "conditions",
         "Die Aufsicht erwartet verantwortliche Personen, die bei Bedarf eingreifen können, und eine informierte Geschäftsleitung. Eine Regel kann sich nicht selbst beaufsichtigen.", "§§ 23, 29 VAG"),
    Task("worklist", "compliance", "Vertretung im Arbeitskorb benennen", ("worklist_deputy_assignment",), "required", "human",
         "Die Geschäftsleitung benennt je Art von Fall eine Vertretung.", "Erinnerungen entstehen von selbst.", "Die Benennung.", "conditions",
         "Zuständigkeiten sind klar zuzuweisen.", "§ 23 VAG"),
    Task("ai-access", "compliance", "Zugang zu KI-Modellen, Zuordnung und Monatsbudget festlegen", ("ai_switch_change", "ai_budget_change", "ai_assignment_change"), "required", "human",
         "Die Technik schaltet externe Anbieter und den eigenen Modellserver getrennt ein oder aus und ordnet jeder Anwendung ein Modell zu. Die Geschäftsleitung legt das Monatsbudget fest.",
         "Keine. Sperre bei Erreichen des Budgets und Protokoll jeder Anfrage laufen schon ohne Mitarbeitende.", "Einschalten, Ausschalten, Wahl des Modells und Höhe des Budgets.", "conditions",
         "Verantwortliche Personen müssen bei automatisierten Abläufen eingreifen können. Welche Daten hinausgehen dürfen, entscheidet eine feste Regel, nicht der Schalter.", "§ 23 VAG"),
    Task("ai-paths", "compliance", "Externe KI-Wege rechtlich prüfen und freigeben", ("ai_path_release", "ai_path_revocation"), "required", "human",
         "Die Rolle legal prüft Vertrag, Region, Aufbewahrung und Training eines Anbieters und gibt ihn befristet für interne Angaben frei.",
         "Keine. Ablauf der Frist und Sperre bei geänderter Region wirken schon ohne Mitarbeitende.", "Prüfung, Freigabe und Widerruf.", "conditions",
         "Wer Aufgaben an Dienstleister gibt, bleibt verantwortlich. Ob ein Vertrag genügt, ist eine rechtliche Beurteilung.", "§§ 23, 32 VAG"),
    Task("ai-model-release", "compliance", "Modelle je Anwendung freigeben", ("ai_model_release", "ai_model_revocation"), "required", "human",
         "Die Rolle legal, für Kundendaten die Geschäftsleitung, sieht Kennzahlen, Abweichungen und Zahl der Messungen und gibt ein Modell für eine Anwendung frei oder widerruft das.",
         "Keine. Messung, Vergleich mit den Schwellen und Ende der Freigabe laufen schon ohne Mitarbeitende.", "Freigabe und Widerruf.", "conditions",
         "Automatische Abläufe sind vor dem Einsatz zu prüfen, dafür steht eine verantwortliche Person ein. Wer misst, gibt nicht selbst frei.", "§ 23 VAG"),
    Task("cross-test", "compliance", "Modelle messen, an Modellen testen und Fälle beurteilen", ("model_check", "cross_test_run", "cross_test_verdict", "cross_test_adoption"), "required", "partly",
         "Die Technik startet Messungen und Läufe. Die Rolle legal beurteilt abweichende Fälle und eine Stichprobe der bestandenen, je zwei Personen, und übernimmt geprüfte Läufe in den Fallbestand.",
         "Erzeugen, Beantworten, Vergleich und Auswahl der Fälle laufen ohne Mitarbeitende.", "Start mit Kostengrenze, die Urteile und die Übernahme.", "conditions",
         "Ein von einem Modell erzeugter Wahrheitswert ist nicht geprüft. Ob er stimmt, beurteilen fachkundige Personen.", "§ 23 VAG, Art. 14 KI-VO"),
    Task("sanctions-hits", "compliance", "Mögliche Sanktionstreffer klären und melden", ("sanctions_hit_decision", "sanctions_report_submission"), "exception", "human",
         "Eine Regel vergleicht alle Kunden und jeden Empfänger mit der Sanktionsliste und hält bei einem Treffer die Zahlung an. Die Rolle „legal“ klärt den Treffer am selben Tag und trägt eine Meldung ein.",
         "Die Meldung wird ausgefüllt vorbereitet.", "Feststellen, ob dieselbe Person gemeint ist, und die Meldung an die Behörde.", "conditions",
         "Gelistete dürfen kein Geld erhalten. Namen sind mehrdeutig, und eine falsche Sperre trifft einen Unbeteiligten erheblich.", "Art. 22 DSGVO; § 18 AWG", ("Abruf der echten Liste der EU",)),
    Task("supervisory-report", "compliance", "Quartalsbericht", ("supervisory_report_draft", "supervisory_report_approval", "supervisory_report_return"), "required", "human",
         "Den Entwurf erstellt und prüft eine Regel nach jedem Quartal. Die Geschäftsleitung gibt ihn frei oder zurück.", "Keine weitere Regel. Eine neue Fassung nach späteren Buchungen startet eine Person, damit eine freigegebene nicht unbemerkt altert.",
         "Freigabe oder Rückgabe, Klärung offener Punkte.", "conditions",
         "Angaben an die Aufsicht müssen vollständig, aktuell und genau sein. Dafür steht das Unternehmen ein. Der heutige Bericht bleibt intern.", "§ 43 VAG"),
    Task("board-resolutions", "compliance", "Wesentliche Entscheidungen beschließen", ("board_resolution_proposal", "board_resolution_vote"), "required", "human",
         "Mitarbeitende legen Beschlüsse vor. Zwei Mitglieder der Geschäftsleitung stimmen ab. Unvereinbare Rollen schließt eine Regel aus.",
         "Keine weitere Regel. Prüfung, Auszählung und Besetzung laufen schon ohne Mitarbeitende.", "Vorlage und beide Stimmen.", "conditions",
         "Die Leitung handelt durch natürliche Personen. Wesentliche Entscheidungen brauchen nach der Auslegung der BaFin zwei davon.", "§§ 23, 24 VAG"),
    Task("key-functions", "compliance", "Wechsel in Schlüsselfunktionen anzeigen", ("key_function_notice",), "required", "automate",
         "Eine Person sendet die Anzeige außerhalb der App und trägt den Tag ein.", "Mit einem echten Meldeweg sendet eine Regel die Anzeige nach dem Beschluss.", "Nichts, sobald ein Meldeweg besteht.", "clear",
         "Verlangt ist die unverzügliche Anzeige, nicht wer sie absendet.", "§ 47 VAG; Art. 37 DSGVO"),
    Task("incidents", "compliance", "IT-Vorfälle und Datenpannen bearbeiten",
         ("incident_report", "incident_assessment", "incident_measure", "incident_submission", "incident_customer_notice", "incident_notice_waiver", "incident_closure"), "required", "partly",
         "Mitarbeitende melden Vorfälle, stellen Merkmale fest, beurteilen das Risiko und geben Meldungen ab. Vorschlag, Fristen, Entwürfe, Schreiben und Erinnerungen entstehen nach Regeln.",
         "Betroffene Kunden aus Zugriffsprotokollen ermitteln und Meldungen über die Portale der Behörden abgeben.", "Beurteilung des Risikos, Ergänzung der Entwürfe und Abschluss.", "conditions",
         "Die Bewertung des Risikos für Betroffene ist eine Prognose, für die der Verantwortliche einsteht. Die Schwellen der Einstufung sind fest.", "Art. 17 bis 19 DORA; Art. 33, 34 DSGVO",
         ("Schritt 76",)),
    Task("service-providers", "compliance", "Dienstleister einstufen und überwachen", ("provider_assessment",), "required", "human",
         "Das Verzeichnis findet Dienstleister im Code. Mitarbeitende stufen sie ein und benennen die beauftragte Person. Fehlende Angaben, Anzeigen und Personen meldet der Arbeitskorb.",
         "Verfügbarkeit und Fehler der Dienstleister messen.", "Einstufung, Beauftragung und Plan für den Ausstieg.", "conditions",
         "Das Unternehmen bleibt für ausgegliederte Aufgaben verantwortlich. Ob eine Aufgabe wichtig ist, ist eine Wertung.", "§ 32 VAG; Art. 28 DORA"),
    Task("privacy-records", "compliance", "Datenschutz-Nachweise bestätigen", ("privacy_record_save", "privacy_advice"), "required", "human",
         "Verzeichnis, Löschplan und Entwurf der Folgenabschätzung entstehen aus den Katalogen. Personen ergänzen die Bewertung, der Datenschutz rät, die Geschäftsleitung bestätigt.",
         "Lücken im Entwurf mit Angaben aus dem Betrieb füllen.", "Risiken bewerten, Rat geben und bestätigen.", "conditions",
         "Der Verantwortliche trägt die Bewertung und holt den Rat ein.", "Art. 30, 35 DSGVO"),
    Task("product-approval", "development", "Produkte und Tarife freigeben", ("product_dossier_save", "product_opinion", "product_sale_stop"), "required", "human",
         "Produktangaben, Tarifprüfung und Kennzahlen entstehen nach Regeln. Personen beschreiben Zielmarkt und Risiken, die Versicherungsmathematik nimmt Stellung, die Geschäftsleitung entscheidet.",
         "Statistische Grundlage aus echten Schäden berechnen.", "Zielmarkt und Risiken bewerten, Stellung nehmen, freigeben oder anhalten.", "conditions",
         "Das Gesetz verlangt vor dem Verkauf eine interne Freigabe mit Zielmarkt.", "§§ 23, 31 VAG"),
)
_TASK_OF = {event: task for task in TASKS for event in task.events}


def task_of(event):
    """Aufgabe, in der Mitarbeitende diesen Vorgang auslösen, oder ``None``."""
    return _TASK_OF.get(event)
