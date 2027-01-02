"""Verzeichnis der automatischen Abläufe, siehe docs/betrieb/aufsicht-automatik.md.

Jeder Vorgang, den eine Regel ohne Zutun einer Person auslöst, gehört zu mindestens einem Ablauf. Das prüft
``tests/test_aufsicht_automatik.py``. Regelversionen stehen in ``backend/jobs/rulesets.py``, Zuständige in der Datenbank.
"""
from dataclasses import dataclass

CONCLUSION, INVITATIONS, RENEWALS, ADJUSTMENTS = "application-conclusion", "portal-invitations", "contract-renewals", "premium-adjustments"
INVOICES, DUNNING, PROPOSALS, WITHDRAWALS, REFUNDS = "follow-up-invoices", "dunning", "termination-proposals", "withdrawal-check", "withdrawal-refunds"
EVENTS, DELIVERY, MAIL, MAILBOX, DISPUTES = "event-decisions", "document-delivery", "mail-hints", "mailbox", "disputes"
EXPERIMENTS, OVERSIGHT, WORKLIST = "experiments", "automation-oversight", "worklist-reminders"
EXPERIMENT_STARTS, TARIFF_ADOPTION, STAFF_ACCOUNTS, PRODUCT_IDEAS = "experiment-start", "tariff-adoption", "staff-accounts", "product-ideas"
LEGAL, OPINIONS, AGENT, MARKET = "legal-updates", "legal-opinions", "legal-agent", "market-updates"
DEFERRALS, DISPUTE_REMEDIES, JUDGMENT_PAYMENTS, RECOVERY_PROPOSALS = "payment-deferrals", "dispute-remedies", "judgment-payments", "recovery-proposals"
DELIVERY_RETRIES, REVIEW_CLOSURE, ERASURE = "delivery-retries", "event-review-closure", "erasure-runs"
CLAIM_ANALYSIS = "claim-analysis"
SMALL_CLAIMS = "small-claims"
MESSAGE_TRIAGE = "message-triage"
MESSAGE_ANSWERS = "message-answers"
LETTER_READING = "letter-reading"
QUARTERLY_REPORTS = "quarterly-reports"
BANK, SANCTIONS = "bank-statements", "sanctions-screening"
OWN_REQUESTS, BIRTH_DATES, DUPLICATES = "own-data-requests", "birth-date-corrections", "duplicate-offers"
DEATH_PROTECTION, TRANSFERS = "death-report-protection", "contract-transfers"
INCIDENTS = "incident-watch"
IT_OPERATIONS = "it-operations"
PRODUCT_MONITORING = "product-monitoring"
DISCLOSURES = "disclosure-deadlines"
ANNUITIES = "annuity-payments"
RECOURSE = "recourse-demands"


@dataclass(frozen=True)
class Process:
    code: str
    title: str
    purpose: str
    held: str        # Was während des Anhaltens geschieht
    provisions: str  # Rechtliche Grundlage der Einschätzung
    opinions: tuple[str, ...]
    events: tuple[str, ...]
    page: str        # Arbeitsbereich, in dem eine Person wartende Fälle findet
    decides: bool = False  # Entscheidet über Rechte oder Geld einzelner Kunden
    trial: bool = False    # Rechnet ohne Freigabe nur mit. Auch ein neuer Bestand beginnt so.

    def __post_init__(self):
        if not all((self.code, self.title, self.purpose, self.held, self.provisions, self.opinions, self.events, self.page)):
            raise ValueError(f"Die Angaben zum Ablauf {self.code} sind unvollständig.")


PROCESSES = {item.code: item for item in (
    Process(CONCLUSION, "Anträge abschließen", "Entscheidet nach den Annahmeregeln über Anträge und stellt den Vertrag aus.",
            "Anträge bleiben gespeichert. Neue Anträge werden nicht geprüft. Mitarbeitende können Anträge einzeln prüfen und abschließen.", "Art. 22 DSGVO; § 1 VVG", ("G1", "B1", "B2"),
            ("application_assessment", "identity_match", "identity_proof_request", "identity_proof_expiry", "start_confirmation_request", "start_confirmation_expiry", "inquiry_closure",
             "application_refusal", "application_rejection", "contract_issue"), "#/applications", True),
    Process(INVITATIONS, "Zum Portal einladen", "Versendet Codes für den Zugang zum Kundenportal und beendet abgelaufene Codes.",
            "Einladungen bleiben offen und gehen nach der Fortsetzung hinaus.", "Art. 32 DSGVO", ("B25",),
            ("portal_invitation", "portal_code_request", "portal_code_expiry"), "#/deliveries"),
    Process(RENEWALS, "Verträge verlängern", "Verlängert befristete Verträge um höchstens ein Jahr.",
            "Verträge werden nicht verlängert. Vor ihrem Ende muss der Ablauf weiterlaufen, sonst fehlt die Verlängerung.", "§ 11 VVG", ("G1", "B8"),
            ("contract_renewal",), "#/policies", True),
    Process(ADJUSTMENTS, "Beiträge anpassen", "Setzt eine Anpassung, die zwei Personen der Geschäftsleitung beschlossen haben, je Vertrag um.",
            "Kein Beitrag ändert sich. Mitteilungen gehen nicht hinaus.", "§ 40 VVG; § 23 VAG", ("G1", "B7"), ("premium_adjustment",), "#/premium-adjustments", True),
    Process(INVOICES, "Folgerechnungen erstellen", "Erstellt je Versicherungsjahr oder Rate die Rechnung.", "Fällige Rechnungen entstehen nach der Fortsetzung.", "§ 33 VVG", ("B12",),
            ("invoice_creation",), "#/policies", True),
    Process(DUNNING, "Mahnen", "Mahnt überfällige Beiträge in zwei Stufen.", "Es entsteht keine Mahnung. Zahlungen werden weiter gebucht.", "§ 38 VVG", ("G1", "B13"),
            ("dunning_notice",), "#/policies", True),
    Process(PROPOSALS, "Kündigungen vorschlagen", "Legt einer Person Gründe für eine Kündigung vor. Er kündigt nie selbst.",
            "Es entstehen keine Vorschläge. Mitarbeitende können Voraussetzungen je Vertrag selbst prüfen.", "§§ 11, 38 VVG; Art. 22 DSGVO", ("G1", "B8", "B10"),
            ("termination_proposal", "nonrenewal_proposal"), "#/policies"),
    Process(WITHDRAWALS, "Widerrufe prüfen", "Ordnet Widerrufe einem Vertrag zu und entscheidet nach der Frist.",
            "Der Eingang wird weiter sofort bestätigt und zählt für die Frist. Mitarbeitende können je Antrag entscheiden.", "§§ 8, 9 VVG; § 355 BGB", ("G1", "B3"),
            ("withdrawal_check", "application_withdrawal"), "#/applications", True),
    Process(BANK, "Kontoauszüge zuordnen", "Bucht eindeutige Umsätze, gibt unklare an eine Person und vergleicht täglich Bank und Buchung.",
            "Eingelesene Umsätze warten. Solange wird niemand gemahnt. Mitarbeitende können Zahlungen von Hand buchen und Umsätze zuordnen.", "§ 38 VVG; § 29 VAG", ("B12", "B18"),
            ("bank_entry_assignment", "payment_receipt", "payment_reversal", "claim_repayment", "bank_reconciliation", "insurer_message"), "#/bank"),
    Process(SANCTIONS, "Namen mit Sanktionslisten vergleichen", "Holt täglich die Liste, prüft alle Kunden und jede Zahlung. Einen Treffer klärt immer eine Person.",
            "Keine Zahlung verlässt das System.", "§ 18 AWG; § 23 VAG; Art. 22 DSGVO", ("B34",), ("sanctions_list_update", "sanctions_screening"), "#/bank"),
    Process(REFUNDS, "Guthaben auszahlen", "Bildet zu jedem Guthaben, das dem Kunden zusteht, einen Auftrag und zahlt ihn nach der Sanktionsprüfung aus.",
            "Es wird nichts ausgezahlt. Die gesetzliche Frist für die Erstattung nach einem Widerruf läuft weiter.", "§§ 8, 9, 39 VVG; § 357a BGB", ("B3", "B12"),
            ("refund_order", "refund_payout", "payment_default_cure"), "#/policies", True),
    Process(EVENTS, "Vertragsereignisse auswerten", "Prüft, ob zu jedem Ereignis die erwarteten Folgen vorliegen, und füllt sonst die Prüfliste.",
            "Ereignisse bleiben in der Warteschlange.", "§ 23 VAG", ("B24",), ("event_evaluation",), "#/event-reviews"),
    Process(DELIVERY, "Dokumente versenden", "Stellt Schreiben im Portal oder per Post zu und hält den Zugang der letzten Mahnung fest.",
            "Schreiben bleiben im Versand offen. Fristen, die mit dem Zugang beginnen, beginnen später.", "§ 126b BGB; § 38 VVG", ("B22",),
            ("document_delivery", "receipt_proof", "mail_notice"), "#/deliveries"),
    Process(MAIL, "Auf neue Post hinweisen", "Weist per E-Mail auf ungelesene Nachrichten im Portal hin.", "Es gehen keine Hinweise hinaus. Nachrichten stehen weiter im Portal.",
            "Art. 6 DSGVO", ("B22",), ("mail_notice",), "#/mailbox"),
    Process(MAILBOX, "Postfach überwachen", "Prüft hochgeladene Dateien und meldet überfällige Anliegen.", "Zuständigkeiten und Fristen prüft die Person im Postfach selbst.",
            "§ 23 VAG; Art. 32 DSGVO", ("B22",), ("conversation_supervision", "file_check"), "#/mailbox"),
    Process(DISPUTES, "Einsprüche und Verfahren überwachen", "Sichert Zuständigkeiten, erinnert an Fristen und lässt ausgeglichene Klagevorschläge verfallen.",
            "Fristen laufen weiter. Ohne Erinnerung muss die zuständige Person sie selbst verfolgen.", "§ 23 VAG", ("B20", "B21"),
            ("dispute_supervision", "proceeding_supervision", "recovery_lapse"), "#/disputes"),
    Process(EXPERIMENTS, "Experimente beenden und auswerten", "Hält das Ende der Laufzeit fest, wertet aus und löscht einzelne Daten nach der Frist.",
            "Auswertung und Löschung verzögern sich. Ein laufendes Experiment lässt sich weiter abschalten.", "Art. 5, 6 DSGVO", ("B27",),
            ("experiment_end", "experiment_evaluation", "experiment_data_deletion"), "#/experiments"),
    Process(EXPERIMENT_STARTS, "Experimente einer freigegebenen Art starten", "Startet Entwürfe, die in eine freigegebene Testart passen, und schaltet sie nach deren Abbruchregel ab.",
            "Entwürfe warten auf zwei Freigaben. Laufende Experimente lassen sich weiter abschalten.", "Art. 5, 6, 21 DSGVO", ("B27",), ("experiment_start", "experiment_shutdown"), "#/experiments"),
    Process(TARIFF_ADOPTION, "Erkannte Tarife übernehmen", "Übernimmt eindeutige Tarifvorschläge, sobald die Fehlerquote über mindestens 200 geprüfte Vorschläge klein ist.",
            "Jeden Vorschlag entscheidet eine Person.", "§ 23 VAG", ("B28",), ("market_tariff_decision", "market_capture", "market_page_registration", "market_provider_link"), "#/market-products"),
    Process(STAFF_ACCOUNTS, "Konten aus der Personaldatei führen", "Legt für Mitarbeitende Konten mit der Rolle internal an und sperrt sie am Austrittstag. Vergibt nie besondere Rechte.",
            "Konten legt und sperrt ein Admin von Hand.", "Art. 32 DSGVO; § 26 BDSG", ("B26",), ("account_creation", "account_disabling"), "/verwaltung#/accounts"),
    Process(PRODUCT_IDEAS, "Leistungsideen neu berechnen", "Rechnet jede Leistungsidee nach neuen Schäden, Regeln oder Produktversionen neu.", "Mitarbeitende starten Auswertungen selbst.",
            "§ 23 VAG", ("B29",), ("benefit_simulation",), "#/product-development"),
    Process(OVERSIGHT, "Automatische Abläufe beobachten", "Zieht Stichproben und erstellt den monatlichen Bericht für die Geschäftsleitung.",
            "Es entstehen weder Stichproben noch Berichte.", "§§ 23, 29 VAG", ("G2", "B33"), ("automation_sample_draw", "automation_report"), "#/oversight"),
    Process(QUARTERLY_REPORTS, "Quartalsbericht entwerfen", "Stellt nach dem Ende eines Quartals Kennzahlen zu Verträgen, Beiträgen, Schäden, Zahlungen und Reserven zusammen. Freigeben muss sie die Geschäftsleitung.",
            "Es entstehen keine Entwürfe. Mitarbeitende können sie selbst erstellen.", "§§ 23, 43 VAG", ("B32",), ("supervisory_report_draft",), "#/reports"),
    Process(WORKLIST, "An Fristen erinnern", "Erinnert die Vertretung drei Werktage vor Ablauf einer Frist im Arbeitskorb.",
            "Es entstehen keine Erinnerungen. Fristen stehen weiter im Arbeitskorb.", "§ 23 VAG", ("B33",), ("worklist_reminder",), "#/worklist"),
    Process(LEGAL, "Rechtsquellen abgleichen", "Ruft Gesetze, Urteile und Positionen der Aufsicht ab.", "Der Bestand altert. Mitarbeitende können einen Abruf selbst starten.",
            "§ 29 VAG", ("B30",), ("legal_source_update", "legal_decision_withdrawal"), "#/legal/aktualisierung"),
    Process(OPINIONS, "Gutachten übernehmen", "Prüft Zitate neuer Gutachten und legt die Texte zur Freigabe vor.", "Neue Fassungen werden nicht übernommen.", "§ 29 VAG", ("B31",),
            ("legal_opinion_proposal",), "#/legal"),
    Process(AGENT, "KI-Agent für Rechtsfragen", "Beantwortet Aufträge mit einem selbst betriebenen Modell. Er speichert nur Entwürfe.", "Aufträge warten.",
            "Art. 4 KI-Verordnung; § 29 VAG", ("G3", "B31"), ("agent_run",), "#/legal/ki-agent"),
    Process(CLAIM_ANALYSIS, "Schadenauswertung", "Liest mit einem selbst betriebenen Modell Angaben aus Schäden aus und schätzt die Deckung ein. Speichert nur Vorschläge.",
            "Auswertungen warten. Schäden werden ohne sie bearbeitet.", "Art. 9, 22 DSGVO; Art. 4 KI-Verordnung", ("G1", "G3", "B16"), ("claim_analysis",), "#/claims"),
    Process(SMALL_CLAIMS, "Kleine Schäden zusagen", "Sagt eindeutige kleine Sachschäden voll zu und zahlt sie bis zu einer festen Grenze. Lehnt nie ab und kürzt nie.",
            "Die Regel rechnet nur mit. Über jeden Schaden entscheidet eine Person.", "§ 37 BDSG; Art. 22, 35 DSGVO; §§ 14, 100 VVG; § 29 VAG", ("G1", "B16", "B17", "B18", "N10"),
            ("claim_grant_check", "claim_review", "claim_decision", "claim_payment_proposal", "claim_payment_approval", "claim_hint_scan", "claim_hint_deletion"), "#/claims", True, True),
    Process(MESSAGE_TRIAGE, "Nachrichten einordnen", "Ergänzt mit einem selbst betriebenen Modell Hinweise auf Kündigung, Widerruf, Einspruch und einfache Fragen. Entfernt keinen Hinweis der festen Regel.",
            "Nachrichten warten auf eine Person. Die feste Regel markiert eilige weiter.", "§ 130 BGB; Art. 4 KI-Verordnung", ("B22", "N22"), ("message_triage",), "#/mailbox"),
    Process(MESSAGE_ANSWERS, "Einfache Fragen beantworten", "Beantwortet fünf bekannte Fragen mit festen Sätzen aus dem Vertrag. Entscheidet nichts und lehnt nichts ab.",
            "Jede Antwort bleibt ein Entwurf für die zuständige Person.", "Art. 50 KI-Verordnung; § 6 VVG", ("B22", "N3"), ("message_answer",), "#/mailbox", True),
    Process(LETTER_READING, "Schreiben auslesen", "Benennt mit einem selbst betriebenen Modell Fristen, Termine und Aktenzeichen in Schreiben. Trägt keine Frist ein.",
            "Schreiben prüft eine Person ohne Vorschläge der KI. Die feste Regel zeigt mögliche Fristen weiter.", "§ 233 ZPO; Art. 4 KI-Verordnung", ("B21", "N22"), ("letter_reading",), "#/disputes"),
    Process(MARKET, "Marktquellen abrufen", "Ruft freigegebene Seiten und das Verzeichnis der Anbieter ab und schlägt erkannte Tarife vor.",
            "Der Marktkatalog altert. Mitarbeitende können einzelne Seiten selbst abrufen.", "§ 23 VAG", ("B28",),
            ("market_fetch", "market_register_import", "market_tariff_recognition"), "#/market-products"),
    Process(DEFERRALS, "Zahlungsaufschub zusagen", "Sagt einen kurzen Aufschub zu und gibt jeden anderen Antrag an eine Person. Lehnt nie ab.",
            "Jeder Antrag geht als Anliegen an eine Person.", "§ 38 VVG; Art. 22 DSGVO", ("G1", "B13"), ("payment_deferral",), "#/mailbox", True),
    Process(DISPUTE_REMEDIES, "Eindeutige Einsprüche anerkennen", "Gibt einem Einspruch statt, wenn der angegriffene Punkt nachweislich erledigt ist. Weist nie zurück.",
            "Jeden Einspruch entscheidet eine unbeteiligte Person.", "Art. 22 DSGVO", ("G1", "B20"), ("dispute_decision",), "#/disputes", True),
    Process(JUDGMENT_PAYMENTS, "Urteile zur Zahlung vorschlagen", "Setzt ein rechtskräftiges Urteil mit festem Betrag um. Die Zahlung gibt eine Person frei.",
            "Die zuständige Person setzt jedes Urteil selbst um.", "§ 106 VVG", ("B21",),
            ("proceeding_implementation", "claim_decision", "claim_payment_proposal"), "#/disputes", True),
    Process(RECOVERY_PROPOSALS, "Mahnbescheide vorschlagen", "Schlägt überfällige Beiträge nach festen Merkmalen vor. Eine sachkundige Person gibt frei.",
            "Es entstehen keine Vorschläge. Der Arbeitskorb nennt drohende Verjährungen weiter.", "§§ 195, 199, 204 BGB; § 2 RDG", ("B14",),
            ("recovery_proposal",), "#/recoveries", True),
    Process(DELIVERY_RETRIES, "Versand wiederholen", "Gibt einen gescheiterten Versand nach drei Tagen einmal neu frei, dann per Post.", "Gescheiterte Schreiben warten auf eine Person.",
            "§ 126b BGB", ("B22",), ("delivery_retry",), "#/deliveries"),
    Process(REVIEW_CLOSURE, "Prüfliste nachhalten", "Schließt Einträge, deren fehlendes Dokument inzwischen vorliegt.", "Einträge bleiben für eine Person stehen.",
            "§ 23 VAG", ("B24",), ("event_review_closure", "event_document_reissue"), "#/event-reviews"),
    Process(ERASURE, "Löschlauf", "Löscht monatlich nach festem Plan, mit Sicherung und Obergrenze.",
            "Es wird nichts von selbst gelöscht. Ein Admin kann Läufe weiter ansehen und freigeben.", "Art. 17 DSGVO; § 35 BDSG", ("B23",),
            ("erasure_preview", "erasure_approval", "erasure_rejection"), "/verwaltung#/erasure"),
    Process(OWN_REQUESTS, "Datenschutzersuchen im Portal", "Erteilt Auskunft, nimmt Löschersuchen an und schränkt die Verarbeitung ein. Lehnt nie ab.",
            "Jedes Ersuchen geht als Anliegen an eine Person. Die gesetzliche Frist von einem Monat läuft weiter.", "Art. 12, 15, 17, 18, 22 DSGVO", ("G1", "B23"),
            ("customer_disclosure", "erasure_request", "processing_restriction"), "#/mailbox", True),
    Process(BIRTH_DATES, "Geburtsdatum berichtigen", "Berichtigt nach Eingabe des Kunden, bei anderem Beitrag nur mit Nachweis und Zustimmung. Lehnt nie ab.",
            "Jede Berichtigung geht als Anliegen an eine Person.", "Art. 16, 22 DSGVO; § 19 VVG", ("G1", "B4"), ("birth_date_correction",), "#/mailbox", True),
    Process(DUPLICATES, "Dubletten zur Bestätigung anbieten", "Erkennt einen zweiten Datensatz derselben Person und sendet auf Wunsch einen Code an die gemeinsame Anschrift.",
            "Die Bitte des Kunden geht als Anliegen an eine Person.", "Art. 5, 32 DSGVO", ("B2",), ("portal_code_request",), "#/mailbox"),
    Process(DEATH_PROTECTION, "Bei Sterbemeldungen schützen", "Hält bei einer passenden Online-Meldung Mahnungen an und informiert den Kunden.",
            "Meldungen werden gespeichert, Mahnungen laufen weiter. Eine Person hält sie selbst an.", "Art. 5, 22 DSGVO", ("B6",),
            ("death_report_intake", "death_report_confirmation"), "#/death-reports"),
    Process(TRANSFERS, "Verträge übertragen", "Prüft nach der Zustimmung beider Seiten die Annahmeregeln und führt die Übertragung nach der Widerrufsfrist aus.",
            "Zustimmungen gehen an eine Person. Fällige Übertragungen werden nicht ausgeführt.", "§§ 311, 415 BGB; § 7 VVG; Art. 22 DSGVO", ("B5",),
            ("policy_transfer_consent", "policy_transfer_execution", "policy_transfer_expiry", "policyholder_change"), "#/transfers", True),
    Process(INCIDENTS, "Vorfälle überwachen", "Legt bei auffällig vielen gescheiterten Anmeldungen einen Vorfall an und erinnert an Meldefristen.",
            "Angriffe auf Anmeldungen bleiben unbemerkt, Erinnerungen entfallen. Fristen laufen weiter und stehen auf der Seite der Vorfälle.", "Art. 10, 17, 19 DORA; Art. 33 DSGVO",
            ("B36",), ("incident_detection", "incident_reminder"), "#/incidents"),
    Process(IT_OPERATIONS, "Daten sichern und Systeme erfassen", "Sichert täglich alle Daten, stellt wöchentlich eine Sicherung zur Probe wieder her und hält das Systemverzeichnis aktuell.",
            "Es entstehen keine neuen Sicherungen. Bei einem Ausfall gehen alle Daten seit der letzten verloren. Mitarbeitende können von Hand sichern.", "Art. 8, 12 DORA; Art. 32 DSGVO",
            ("B37",), ("backup_creation", "backup_test", "backup_expiry", "system_register_update"), "#/it-operations"),
    Process(PRODUCT_MONITORING, "Produkte überwachen", "Berechnet jeden Monat Kennzahlen je Produkt und verlangt bei Abweichungen eine neue Prüfung.",
            "Es entstehen keine neuen Kennzahlen. Der Verkauf läuft weiter, Termine für die jährliche Prüfung bleiben im Arbeitskorb.", "§ 23 VAG",
            ("B39",), ("product_metrics",), "#/product-approval"),
    Process(ANNUITIES, "Fällige Renten zahlen", "Zahlt freigegebene Renten nach einem Personenschaden zum fälligen Tag, nach der Sanktionsprüfung.",
            "Fällige Raten bleiben offen. Nach dem Anhalten holt der nächste Lauf sie nach. Bis dahin droht Verzug.", "§ 843 BGB; § 14 VVG",
            ("B42",), ("annuity_payment",), "#/injuries"),
    Process(RECOURSE, "Rückgriff bei Dritten fordern", "Prüft nach jeder Zahlung, ob ein Dritter mithaftet, und stellt klare Forderungen an Unternehmen und Versicherer.",
            "Die Prüfung läuft weiter, jeden Fall entscheidet eine Person mit der Rolle legal. Die Regel stellt keine Forderung.", "§ 86 VVG; Art. 22 DSGVO; § 23 VAG",
            ("G1", "B44"), ("recourse_check",), "#/recourse", True, True),
    Process(DISCLOSURES, "Rechte aus falschen Angaben verfallen lassen", "Schließt Fälle zu falschen Angaben und Gefahrerhöhung, sobald keine Erklärung mehr rechtzeitig zugehen kann.",
            "Abgelaufene Fälle bleiben im Arbeitskorb stehen. Eine verspätete Erklärung verhindert das Programm trotzdem.", "§§ 21, 24 VVG; § 124 BGB",
            ("B40",), ("disclosure_expiry",), "#/disclosure-cases"),
)}
