# Vorgangskatalog

Geschäftsvorfälle wie Kündigung oder Todesfall werden zentral definiert, zusammen mit ihren Folgen. Vorgänge am Vertrag und am Schaden gelten je Sparte und Produktversion. Vorgänge, die in allen Sparten gleich ablaufen, stehen in einem übergreifenden Teil.

## Abnahmekriterien

1. Jeder Vorfall ist an einer Stelle definiert: Auslöser, Voraussetzungen, Wirksamkeitsdatum, Frist und Folgen in ihrer Reihenfolge.
2. Die Sparte definiert Vorfälle, das Produkt wählt aus und kann einzelne Definitionen ersetzen. Nicht ausgewählte Vorfälle sind nicht ausführbar.
3. Die Folgen im Katalog steuern die Ausführung. Ein umgesetzter Vorfall kann keine nur geplante Folge haben, und jede umgesetzte Folge besitzt genau eine Ausführung.
4. Alle Folgen eines Vorfalls entstehen gemeinsam oder gar nicht.
5. Der technische Produktkatalog zeigt Vorfälle und Folgen je Produktversion.
6. Jeder Vorfall nennt seine Pfade von möglichen Startzuständen zu möglichen Endzuständen. Jeder Pfad hat einen eindeutigen Schlüssel.
7. Die Webapp stellt den ganzen Katalog unter den Prozessen als Grafik und als Tabelle dar.
8. Tests vergleichen die Pfade mit dem tatsächlichen Verhalten. Ein Zustandswechsel, der im Katalog fehlt, gilt als Fehler.
9. Jeder Ablauf steht im Katalog. Jede schreibende Route, jeder Tageslauf und jede Anmeldefunktion nennt ihre Vorgänge, sonst schlägt ein Test fehl.
10. Die Webapp zeigt je Vorgang, wo er ausgelöst wird, zu welchem Prozess er gehört und ob der Katalog seine Folgen steuert oder beschreibt. Geplante Vorgänge sind gekennzeichnet.

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/modules/products/business_events.py` | Bausteine, Liste aller Folgen und Voraussetzungen, Prüfregeln |
| `backend/modules/products/states.py` | Gegenstände, ihre Zustände und die Bildung der Pfade |
| `backend/modules/products/line_events.py` | Vorfälle je Sparte mit ihren Zustandsübergängen (`TRANSITIONS`) |
| `business_events` der Produktversion | Auswahl und Abweichungen des Produkts |
| `backend/database/consequences.py` | Ausführung der Folgen in der laufenden Transaktion |
| `backend/processes/termination_reviews.py` | Stand der Rechtsprüfung je Beendigung nach `legal_basis` |
| `backend/processes/staff_tasks.py` | Rolle der Mitarbeitenden je Vorgang, siehe [Mitarbeiterbeteiligung](../kunden/mitarbeit-automatisierung.md) |
| `backend/processes/general_events.py` | Übergreifende Vorgänge mit Pfaden, Voraussetzungen und Folgen |
| `backend/processes/event_catalog.py` | Gesamtkatalog, Zuordnung zu Routen, Tagesläufen und Prozessen |

## Vorfälle der Privathaftpflicht

| Vorfall | Auslöser | Folgen in Reihenfolge | Stand |
| --- | --- | --- | --- |
| `contract_issue` | Versicherer | Vertrag anlegen, Zahlweise vereinbaren, Versicherungsschein, erste Rechnung | umgesetzt |
| `application_withdrawal` | Kunde, Erfassung auch intern | Antrag als widerrufen festhalten, Vertrag aufheben, Beitragsausgleich, Erstattung beauftragen, [Schreiben](../zahlung/widerruf-fristen.md) | umgesetzt |
| `cancellation_withdrawal` | Kunde, Erfassung auch intern, nach einem Einspruch der Versicherer | Vertragsende aufheben, eine ersetzte Kündigung des Kunden wieder gelten lassen, Fortbestand bestätigen, Nachträge, Beitragsausgleich | umgesetzt |
| `payment_default_cure` | Kunde, automatisch mit der [Zahlung](../vertrag/versichererkuendigung.md#zahlung-nach-der-kündigung) | Kündigung aufheben, Schreiben über den Fortbestand, Nachträge, Beitragsausgleich | umgesetzt |
| `address_change` | Kunde, Erfassung auch intern | Anschrift ändern und neu berechnen, Nachtrag, Beitragsausgleich | umgesetzt |
| `household_change` | Kunde, Erfassung intern | Familienstand oder Kinderzahl ändern und neu berechnen, Nachtrag, Beitragsausgleich | umgesetzt |
| `customer_cancellation` | Kunde | Vertragsende, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `payment_default` | Versicherer | Vertragsende, Kündigungsschreiben, Betrag für die Unwirksamkeit festhalten, Beitragsausgleich | umgesetzt |
| `first_premium_rescission` | Versicherer | Vertrag ab Beginn beenden, [Rücktrittsschreiben](../vertrag/versichererkuendigung.md#rücktritt-beim-ersten-beitrag), Betrag für die Unwirksamkeit festhalten, Beitragsausgleich | umgesetzt |
| `insurer_ordinary` | Versicherer | Vertragsende, Kündigungsschreiben, Beitragsausgleich | umgesetzt |
| `insurer_after_claim` | Versicherer | Vertragsende, Kündigungsschreiben, Beitragsausgleich | umgesetzt |
| `disclosure_rescission` | Versicherer | Vertragsende, [Rücktritt wegen falscher Angaben](../vertrag/anzeigepflicht.md), Beitragsausgleich | umgesetzt |
| `disclosure_contest` | Versicherer | Vertragsende, [Anfechtung wegen Täuschung](../vertrag/anzeigepflicht.md), Beitragsausgleich | umgesetzt |
| `disclosure_termination` | Versicherer | Vertragsende, [Kündigung wegen falscher Angaben](../vertrag/anzeigepflicht.md), Beitragsausgleich | umgesetzt |
| `risk_increase_termination` | Versicherer | Vertragsende, [Kündigung wegen Gefahrerhöhung](../vertrag/anzeigepflicht.md), Beitragsausgleich | umgesetzt |
| `disclosure_adjustment` | Versicherer | Richtige Angabe übernehmen und neu berechnen, [Erklärung](../vertrag/anzeigepflicht.md), Nachträge, Beitragsausgleich | umgesetzt |
| `policyholder_death` | Dritte | Vertragsende, Beitragsausgleich, Mahnungen anhalten, Mandat ruhen lassen, Portalzugang sperren, Schreiben an den Ansprechpartner | umgesetzt |
| `policyholder_death_continuation` | Dritte | Vertrag übertragen und neu berechnen, Versicherungsschein für die neue Person, danach wie beim Todesfall ab Beitragsausgleich | umgesetzt |
| `policyholder_death_retraction` | Versicherer | Vertragsstand wiederherstellen, Nachträge, Beitragsausgleich, Schreiben | umgesetzt |
| `birth_date_correction` | Versicherer | Neuberechnung ab Versicherungsbeginn, Nachtrag, Beitragsausgleich | umgesetzt |
| `payment_frequency_change` | Kunde | Zahlweise vereinbaren, Bestätigung | umgesetzt |
| `mandate_grant` | Kunde | Mandat speichern und bisheriges beenden, Bestätigung | umgesetzt |
| `mandate_revocation` | Kunde | Mandat beenden, Bestätigung | umgesetzt |
| `policyholder_change` | Kunde, Erfassung nur intern | Vertrag übertragen und neu berechnen, Schreiben an beide Kunden, Beitragsausgleich | umgesetzt |
| `tariff_change` | Kunde, Erfassung auch intern | Vertrag mit der neuen Produktversion führen und neu berechnen, Nachtrag, Beitragsausgleich | umgesetzt |
| `premium_adjustment` | Versicherer, durch den Tageslauf nach Freigabe | Beitrag anpassen, Mitteilung, Beitragsausgleich | umgesetzt |
| `premium_adjustment_reversal` | Versicherer, nach einem [Einspruch](../schaden/einspruch-entscheidung.md) | Anpassung zurücknehmen, spätere Stände neu berechnen, Nachträge, Beitragsausgleich | umgesetzt |
| `special_cancellation` | Kunde, Erfassung auch intern | Vertragsende zum Anpassungstag, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `customer_after_claim` | Kunde, Erfassung auch intern | Vertragsende ab dem Folgetag, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `customer_after_disclosure` | Kunde, Erfassung auch intern | Vertragsende nach einer Anpassung um mehr als 10 %, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `risk_lapsed` | Kunde, Erfassung auch intern | Vertragsende nach dem [Wegfall des Risikos](../vertrag/anzeigepflicht.md), Bestätigung, Beitragsausgleich | umgesetzt |
| `double_insurance` | Kunde, Erfassung auch intern | Vertragsende wegen doppelter Versicherung, Bestätigung, Beitragsausgleich | umgesetzt |
| `contract_renewal` | Versicherer, durch den Tageslauf | Vertrag verlängern und neu berechnen, Mitteilung, Rechnung | umgesetzt |
| `claim_report` | Kunde, Erfassung auch intern | Schaden mit Teilschäden anlegen, Vertrag festhalten, Deckung je Teilschaden prüfen, Reserven bilden, Eingangsbestätigung | umgesetzt |
| `claim_item_report` | Kunde, Erfassung auch intern | Teilschaden anlegen, Deckung prüfen, Reserve bilden, Bestätigung | umgesetzt |
| `claim_reassignment` | Versicherer | Vertrag neu festhalten, Deckung aller Teilschäden prüfen, Reserven anpassen, Kunden bei einer Abweichung oder entfallenen Entscheidung informieren | umgesetzt |
| `claim_review` | Versicherer | Prüfung mit der zuständigen Person festhalten, fehlende Reserven bilden | umgesetzt |
| `claim_decision` | Versicherer | Je Teilschaden entscheiden, Reserven anpassen, Kunden informieren | umgesetzt |
| `claim_advance_request` | Kunde, Erfassung auch intern | Verlangen eines [Abschlags](../schaden/schadenentscheidung.md#abschlag-bei-langer-prüfung) festhalten | umgesetzt |
| `claim_demand` | Kunde | Hergang, Verantwortung und belegte Forderung für die [Regel für kleine Schäden](../schaden/kleine-schaeden.md) speichern | umgesetzt |
| `claim_advance_decision` | Versicherer | Abschlag oder Ablehnung festhalten, Reserven anpassen, Kunden informieren | umgesetzt |
| `claim_payment_proposal` | Versicherer | Zahlung zur Freigabe vorschlagen | umgesetzt |
| `claim_payment_approval` | Versicherer, zweite Person | Zahlung buchen, Reserve anpassen, Kunden informieren | umgesetzt |
| `claim_repayment` | Versicherer | Rückzahlung buchen, Reserve anpassen | umgesetzt |
| `claim_reclaim_waiver` | Versicherer | Auf eine Rückforderung nach einer [eigenen Klage](../schaden/eigene-klagen.md) verzichten, Reserve anpassen | umgesetzt |
| `claim_payment_rejection` | Versicherer | Ablehnung des Zahlungsvorschlags festhalten | umgesetzt |
| `claim_defence` | Dritte, Erfassung intern | [Klage gegen den Kunden](../schaden/abwehr-fuer-kunden.md) aufnehmen, Zuständigkeit und Kostenreserve festlegen, Schadenreserve anpassen, Kunden informieren | umgesetzt |
| `claim_dialogue_answer` | Kunde, Erfassung auch intern | Antwort im [Schadendialog](../schaden/schadendialog.md) unverändert speichern | umgesetzt |
| `instant_decision_change` | Kunde, Widerruf auch intern | Einwilligung in die [Sofortbearbeitung durch KI](../recht/sofortentscheidung-einwilligung.md) mit Textfassung speichern, beim Ausschalten auch für alle gemeldeten Schäden beenden | umgesetzt |
| `claim_dialogue_completion` | Kunde, Erfassung auch intern | Dialog abschließen, Teilschaden Leistungen zuordnen, Reserve anpassen, bei Änderung Schreiben | umgesetzt |
| `claim_coverage_assignment` | Versicherer | Leistungen oder „nicht gedeckt“ durch eine Person festlegen, Reserve anpassen, bei Änderung Schreiben | umgesetzt |
| `claim_supplement` | Kunde, Erfassung auch intern | Ergänzung zum Schaden speichern | umgesetzt |
| `claim_note` | Versicherer | Interne Notiz speichern | umgesetzt |

`category` trennt den Abschluss (`application`), Beendigungen (`termination`), Änderungen (`change`) und den Ablauf einer Laufzeit (`term`, siehe [Vertragsverlängerung](../vertrag/vertragsverlaengerung.md)). `claim` steht für [Schäden](../schaden/schadenmeldung.md), die den Vertrag nicht ändern. Kündigungsabläufe sehen nur Beendigungen.

Eine Folge mit `after_end` gilt auch für Verträge, die für den Kunden schon beendet oder übertragen sind. Das betrifft beim [Todesfall](../kunden/todesfall.md) Mahnungen, Mandat und Portalzugang.

Eine Folge mit `without_contract` tritt auch ein, wenn zum Antrag noch kein Vertrag besteht. Das betrifft den Widerruf vor dem Vertragsbeginn. Alle anderen Folgen entfallen dann.

Vorfälle, die einen Vertrag bewegen, stehen zusätzlich als [Änderungsschlüssel](../vertrag/aenderungsschluessel.md) in der Datenbank.

## Übergreifende Vorgänge

Diese Vorgänge gelten für alle Sparten. Ihr Ablauf führt die Folgen selbst aus, der Katalog beschreibt sie.

| Bereich | Vorgang | Auslöser | Stand |
| --- | --- | --- | --- |
| Angebot, Antrag und Abschluss | `premium_calculation` Beitragsberechnung | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `offer_creation` Angebot | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `offer_acceptance` Annahme eines Angebots | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `application_information` Unterlagen vor dem Antrag | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `application_submission` Antrag | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `application_assessment` Prüfung eines zurückgehaltenen Antrags | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `identity_resolution` Klärung der Kundenidentität | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `identity_match` Zuordnung nach späterem Volltreffer | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `identity_proof_request` Anfrage zum Identitätsnachweis | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `identity_proof_result` Identitätsnachweis | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `identity_proof_expiry` Entscheidung ohne Identitätsnachweis | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `start_confirmation_request` Anfrage zum Vertragsbeginn | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `start_confirmation` Bestätigung des Vertragsbeginns | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `start_confirmation_expiry` Ablauf der Bestätigungsfrist | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `inquiry_closure` Erledigung einer Anfrage | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `application_refusal` Schreiben zum beendeten Antrag | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `application_assignment` Zuordnung eines Altantrags | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `application_rejection` Ablehnung vor dem Vertragsbeginn | Versicherer | umgesetzt |
| Angebot, Antrag und Abschluss | `withdrawal_declaration` Eingang einer Widerrufserklärung | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `withdrawal_supplement` Berichtigung einer Widerrufserklärung | Kunde | umgesetzt |
| Angebot, Antrag und Abschluss | `withdrawal_check` Wiederholte Prüfung eines Widerrufs | Versicherer | umgesetzt |
| Kunde und Datenschutz | `customer_change` Änderung von Kundendaten | Kunde | umgesetzt |
| Kunde und Datenschutz | `birth_date_preview` Vorschau einer Berichtigung des Geburtsdatums | Kunde | umgesetzt |
| Kunde und Datenschutz | `mail_preference_change` Hinweise per E-Mail an- oder abschalten | Kunde | umgesetzt |
| Kunde und Datenschutz | `mail_code_request` Code zur Bestätigung der E-Mail-Adresse | Kunde | umgesetzt |
| Kunde und Datenschutz | `mail_confirmation` Bestätigung der E-Mail-Adresse | Kunde | umgesetzt |
| Kunde und Datenschutz | `customer_merge` Zusammenführung von Kunden | Versicherer | umgesetzt |
| Kunde und Datenschutz | `customer_merge_reversal` Rücknahme einer Zusammenführung | Versicherer | umgesetzt |
| Kunde und Datenschutz | `customer_disclosure` Auskunft über gespeicherte Daten | Kunde | umgesetzt |
| Kunde und Datenschutz | `erasure_request` Löschersuchen | Kunde | umgesetzt |
| Kunde und Datenschutz | `processing_restriction` Einschränkung der Verarbeitung | Kunde | umgesetzt |
| Kunde und Datenschutz | `processing_release` Aufhebung der Einschränkung | Versicherer | umgesetzt |
| Kunde und Datenschutz | `erasure_hold_placement` Löschsperre setzen | Versicherer | umgesetzt |
| Kunde und Datenschutz | `erasure_hold_release` Löschsperre aufheben | Versicherer | umgesetzt |
| Kunde und Datenschutz | `erasure_preview` Vorschau eines Löschlaufs | Versicherer | umgesetzt |
| Kunde und Datenschutz | `erasure_approval` Freigabe eines Löschlaufs | Versicherer | umgesetzt |
| Kunde und Datenschutz | `erasure_rejection` Verwerfen eines Löschlaufs | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `invoice_creation` Folgerechnung | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `payment_receipt` Zahlungseingang | Kunde | umgesetzt |
| Rechnung, Zahlung und Mahnung | `payment_payout` Auszahlung eines Guthabens | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `payment_reversal` Rücklastschrift oder Korrektur einer Buchung | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `refund_order` Auftrag zur Auszahlung eines Guthabens | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `refund_account` Konto für eine Auszahlung | Kunde | umgesetzt |
| Rechnung, Zahlung und Mahnung | `refund_payout` Auszahlung eines beauftragten Guthabens | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_statement_import` [Kontoauszug](../zahlung/zahlungsverkehr.md) einlesen | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_entry_assignment` Zuordnung eines Umsatzes | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_entry_resolution` Klärung eines unklaren Umsatzes | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_entry_return` Rücküberweisung an den Absender | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_reconciliation` Vergleich von Bank und Buchung | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `bank_deviation_clearance` Erklärung einer Abweichung | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `dunning_notice` Mahnung | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `payment_deferral` Bitte um [Zahlungsaufschub](folgearbeiten.md) | Kunde | umgesetzt |
| Rechnung, Zahlung und Mahnung | `dunning_hold_placement` Mahnsperre setzen | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `dunning_hold_release` Mahnsperre aufheben | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `invoice_waiver` Verzicht auf Beitrag nach einem Einspruch oder einer eigenen Klage | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_proposal` Vorschlag, eine Forderung [gerichtlich geltend zu machen](../schaden/eigene-klagen.md) | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_approval` Freigabe einer Klage oder eines Mahnbescheids | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_rejection` Ablehnung einer Klage oder eines Mahnbescheids | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_withdrawal` Rücknahme eines Klagevorschlags | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_lapse` Verfall eines Klagevorschlags | Versicherer | umgesetzt |
| Rechnung, Zahlung und Mahnung | `recovery_filing` Einreichung einer Klage oder eines Mahnbescheids | Versicherer | umgesetzt |
| Beendigung | `termination_proposal` Vorschlag einer Kündigung wegen Zahlungsverzugs | Versicherer | umgesetzt |
| Beendigung | `nonrenewal_proposal` [Hinweis auf einen Grund gegen die Verlängerung](../vertrag/vertragsverlaengerung.md) | Versicherer | umgesetzt |
| Beendigung | `termination_proposal_rejection` Ablehnung eines Kündigungsvorschlags, mit Begründung aus dem Katalog | Versicherer | umgesetzt |
| Änderung am Vertrag | `adjustment_preview` Vorschau einer Beitragsanpassung | Versicherer | umgesetzt |
| Änderung am Vertrag | `adjustment_approval` Zustimmung zu einer Beitragsanpassung | Versicherer | umgesetzt |
| Änderung am Vertrag | `adjustment_rejection` Verwerfen einer Beitragsanpassung | Versicherer | umgesetzt |
| Änderung am Vertrag | `disclosure_case_opening` [Fall zu falschen Angaben oder Gefahrerhöhung](../vertrag/anzeigepflicht.md) anlegen | Versicherer | umgesetzt |
| Änderung am Vertrag | `disclosure_answer` Stellungnahme zu einem Fall | Kunde | umgesetzt |
| Änderung am Vertrag | `disclosure_decision` Entscheidung über falsche Angaben oder Gefahrerhöhung | Versicherer | umgesetzt |
| Änderung am Vertrag | `disclosure_dispatch` Unterschriebene Erklärung absenden | Versicherer | umgesetzt |
| Änderung am Vertrag | `disclosure_expiry` Ablauf der Rechte aus einem Fall | Versicherer | umgesetzt |
| Änderung am Vertrag | `policy_transfer_invitation` [Einladung zur Vertragsübernahme](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal) | Kunde | umgesetzt |
| Änderung am Vertrag | `policy_transfer_consent` Antwort der neuen Person | Dritter | umgesetzt |
| Änderung am Vertrag | `policy_transfer_review_request` Prüfung der Übertragung verlangen | Dritter | umgesetzt |
| Änderung am Vertrag | `policy_transfer_decision` Entscheidung über eine Übertragung | Versicherer | umgesetzt |
| Änderung am Vertrag | `policy_transfer_withdrawal` Übertragung zurückziehen | Kunde | umgesetzt |
| Änderung am Vertrag | `policy_transfer_expiry` Ablauf einer Einladung | Versicherer | umgesetzt |
| Änderung am Vertrag | `policy_transfer_execution` Übertragung ausführen | Versicherer | umgesetzt |
| Schaden | `claim_analysis` Automatische Auswertung der Schadenangaben | Versicherer | umgesetzt |
| Schaden | `claim_grant_check` [Kleine Schäden nach Regel](../schaden/kleine-schaeden.md) prüfen | Versicherer | umgesetzt |
| Schaden | `claim_hint_review` Auffälligkeit klären | Versicherer | umgesetzt |
| Schaden | `claim_hint_deletion` Auffälligkeiten nach Frist löschen | Versicherer | umgesetzt |
| Schaden | `claim_hint_scan` [Suche nach Auffälligkeiten](../schaden/rueckgriff.md#auffälligkeiten) | Versicherer | umgesetzt |
| Schaden | `claim_hint_switch` Entscheidung über eine Tatsache der Regel | Versicherer | umgesetzt |
| Schaden | `claim_party_report` [Weiteren Beteiligten melden oder berichtigen](../schaden/rueckgriff.md) | Kunde | umgesetzt |
| Schaden | `recourse_check` Prüfung auf einen Rückgriff | Versicherer | umgesetzt |
| Schaden | `recourse_demand` Rückgriff fordern oder ändern | Versicherer | umgesetzt |
| Schaden | `recourse_drop` Rückgriff nicht weiterverfolgen | Versicherer | umgesetzt |
| Schaden | `recourse_answer` Antwort eines Dritten erfassen | Dritter | umgesetzt |
| Schaden | `recourse_receipt` Zahlung oder Verzicht zu einem Rückgriff | Versicherer | umgesetzt |
| Schaden | `claim_analysis_review` Prüfung der automatischen Auswertung | Versicherer | umgesetzt |
| Schaden | `health_staff_admission` [Zulassung für Gesundheitsakten](../schaden/personenschaeden-renten.md) | Versicherer | umgesetzt |
| Schaden | `health_case_opening` Gesundheitsakte anlegen | Versicherer | umgesetzt |
| Schaden | `health_entry` Angaben zur Gesundheit ergänzen | Versicherer | umgesetzt |
| Schaden | `health_member_change` Zuständige für eine Gesundheitsakte ändern | Versicherer | umgesetzt |
| Schaden | `health_consent_record` Einwilligung in die Erhebung von Gesundheitsdaten erfassen | Dritter | umgesetzt |
| Schaden | `health_consent_withdrawal` Widerruf einer Einwilligung erfassen | Dritter | umgesetzt |
| Schaden | `health_document` Unterlage zur Gesundheit speichern | Versicherer | umgesetzt |
| Schaden | `annuity_proposal` Rente festsetzen | Versicherer | umgesetzt |
| Schaden | `annuity_change` Rente ändern oder beenden | Versicherer | umgesetzt |
| Schaden | `annuity_reserve` Rückstellung zu einer Rente bestätigen | Versicherer | umgesetzt |
| Schaden | `annuity_decision` Rente freigeben oder ablehnen | Versicherer | umgesetzt |
| Schaden | `annuity_payment` Fällige Rentenrate zahlen | Versicherer | umgesetzt |
| Schaden | `annuity_review` Rente prüfen | Versicherer | umgesetzt |
| Schaden | `expert_admission` Sachverständige Stelle zulassen | Versicherer | umgesetzt |
| Schaden | `expert_ending` Zulassung einer sachverständigen Stelle beenden | Versicherer | umgesetzt |
| Schaden | `expert_commissioning` Gutachten beauftragen | Versicherer | umgesetzt |
| Schaden | `expert_result` Ergebnis eines Auftrags erfassen | Dritter | umgesetzt |
| Schaden | `expert_invoice` Rechnung zu einem Gutachten prüfen | Dritter | umgesetzt |
| Dokumente und Prüflisten | `document_delivery` Zustellversuch | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `receipt_proof` [Brief mit Zustellnachweis](dokumentenversand.md#nachweis-des-zugangs) | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `document_opening` Öffnen der letzten Mahnung im Portal | Kunde | umgesetzt |
| Dokumente und Prüflisten | `mail_notice` [Hinweis per E-Mail](email-hinweise.md) auf neue Post | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `mail_return` [Unzustellbare E-Mail](email-hinweise.md) | Dritter | umgesetzt |
| Dokumente und Prüflisten | `delivery_retry` Erneute Freigabe des Versands | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `delivery_closure` Versand ohne Zustellung schließen | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `event_evaluation` Auswertung eines Vertragsereignisses | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `event_review_closure` Abschluss eines Eintrags der Prüfliste | Versicherer | umgesetzt |
| Dokumente und Prüflisten | `event_document_reissue` [Fehlendes Dokument nacherzeugen](folgearbeiten.md#fehlende-dokumente-nacherzeugen) | Versicherer | umgesetzt |
| Postfach und Dateien | `customer_message` Nachricht des Kunden | Kunde | umgesetzt |
| Postfach und Dateien | `insurer_message` Nachricht des Versicherers | Versicherer | umgesetzt |
| Postfach und Dateien | `conversation_reading` Lesen einer Nachricht | Kunde | umgesetzt |
| Postfach und Dateien | `conversation_note` Notiz zu einem Anliegen | Versicherer | umgesetzt |
| Postfach und Dateien | `conversation_assignment` Zuständigkeit für ein Anliegen | Versicherer | umgesetzt |
| Postfach und Dateien | `conversation_closure` Abschluss eines Anliegens | Versicherer | umgesetzt |
| Postfach und Dateien | `conversation_supervision` Überwachung des Postfachs | Versicherer | umgesetzt |
| Postfach und Dateien | `conversation_review` [Einordnung eines Anliegens](post-mit-ki.md) | Versicherer | umgesetzt |
| Postfach und Dateien | `message_triage` [Einordnung von Nachrichten mit KI](post-mit-ki.md) | Versicherer | umgesetzt |
| Postfach und Dateien | `message_answer` [Antwort auf einfache Fragen](post-mit-ki.md) | Versicherer | umgesetzt |
| Postfach und Dateien | `file_upload` Eingang einer Datei | Kunde | umgesetzt |
| Postfach und Dateien | `file_check` Erneute Prüfung einer Datei | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_filing` Einspruch oder Beschwerde einlegen | Kunde | umgesetzt |
| Einsprüche und Streitfälle | `dispute_supplement` Ergänzung eines Einspruchs | Kunde | umgesetzt |
| Einsprüche und Streitfälle | `dispute_withdrawal` Rücknahme eines Einspruchs | Kunde | umgesetzt |
| Einsprüche und Streitfälle | `dispute_assignment` Zuständigkeit für einen Einspruch | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_supervision` Überwachung der Einsprüche | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_question` Rückfrage zu einem Einspruch | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_interim_notice` Zwischenbescheid zu einem Einspruch | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_assessment` Bewertung eines Einspruchs | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `dispute_decision` Entscheidung über einen Einspruch | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_opening` Verfahren vor Schlichtung, Aufsicht oder Gericht | Dritte | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_note` Eintrag in einem Verfahren | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_assignment` Zuständigkeit für ein Verfahren | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_result` Ergebnis eines Verfahrens | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_effect` Wirksamkeit eines Ergebnisses | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_implementation` Umsetzung eines Ergebnisses | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_appeal` Rechtsmittel gegen ein Urteil | Dritte | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_cost` Kosten eines Verfahrens | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `deadline_entry` Frist in einem Verfahren eintragen | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_letter` [Schreiben zu einem Verfahren erfassen](post-mit-ki.md) | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `letter_reading` [Auslesen eines Schreibens mit KI](post-mit-ki.md) | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_letter_check` [Prüfung eines Schreibens](post-mit-ki.md) | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `deadline_confirmation` Bestätigung einer Frist | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `deadline_completion` Erledigung einer Frist | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `deadline_cancellation` Aufhebung einer Frist | Versicherer | umgesetzt |
| Einsprüche und Streitfälle | `proceeding_supervision` Überwachung der Verfahren und Fristen | Versicherer | umgesetzt |
| Konten und Anmeldung | `login` Anmeldung | Kontoinhaber | umgesetzt |
| Konten und Anmeldung | `logout` Abmeldung | Kontoinhaber | umgesetzt |
| Konten und Anmeldung | `password_change` Änderung des eigenen Passworts | Kontoinhaber | umgesetzt |
| Konten und Anmeldung | `second_factor_setup` Einrichtung des zweiten Faktors | Kontoinhaber | umgesetzt |
| Konten und Anmeldung | `second_factor_check` Prüfung des zweiten Faktors | Kontoinhaber | umgesetzt |
| Konten und Anmeldung | `personnel_import` Einlesen der Personaldatei | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_creation` Anlage eines Kontos | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_role_change` Änderung der Rollen | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_right_request` Antrag auf ein besonderes Recht | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_right_grant` Freigabe eines besonderen Rechts | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_disabling` Sperrung eines Kontos | Versicherer | umgesetzt |
| Konten und Anmeldung | `account_enabling` Freigabe eines Kontos | Versicherer | umgesetzt |
| Konten und Anmeldung | `portal_invitation` Einladung ins Kundenportal | Versicherer | umgesetzt |
| Konten und Anmeldung | `portal_code_request` Neuer Code für das Kundenportal | Kunde | umgesetzt |
| Konten und Anmeldung | `portal_activation` Zugang einrichten oder Passwort neu setzen | Kunde | umgesetzt |
| Konten und Anmeldung | `portal_code_expiry` Ablauf eines Codes | Versicherer | umgesetzt |
| Konten und Anmeldung | `portal_contract_link` Zuordnung eines weiteren Vertrags | Kunde | umgesetzt |
| Konten und Anmeldung | `portal_confirmation_request` Code für den zweiten Faktor | Kunde | umgesetzt |
| Konten und Anmeldung | `portal_confirmation` Zweiter Faktor im Kundenportal | Kunde | umgesetzt |
| Konten und Anmeldung | `password_reset` Zurücksetzen eines Passworts | Versicherer | umgesetzt |
| Konten und Anmeldung | `second_factor_reset_request` Antrag auf Zurücksetzen des zweiten Faktors | Versicherer | umgesetzt |
| Konten und Anmeldung | `second_factor_reset` Zurücksetzen des zweiten Faktors | Versicherer | umgesetzt |
| Experimente | `element_catalogue_release` Freigabe der Schutzstufen | Versicherer | umgesetzt |
| Experimente | `experiment_registration` Eintrag eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_approval` Freigabe eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_kind_approval` Freigabe einer Testart | Versicherer | umgesetzt |
| Experimente | `experiment_kind_revocation` Rücknahme einer Testart | Versicherer | umgesetzt |
| Experimente | `experiment_start` Start eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_shutdown` Abschaltung eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_end` Ende der Laufzeit eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_evaluation` Auswertung eines Experiments | Versicherer | umgesetzt |
| Experimente | `experiment_assignment` Zuteilung einer Variante | Versicherer | umgesetzt |
| Experimente | `experience_observation` Anzeige oder Bedienung einer Stelle | Kunde | umgesetzt |
| Experimente | `experiment_objection` Widerspruch gegen die Messung oder dessen Rücknahme | Kunde | umgesetzt |
| Experimente | `experiment_data_deletion` Löschung einzelner Experimentdaten | Versicherer | umgesetzt |
| Marktkatalog | `market_source_registration` Eintrag einer Marktquelle | Versicherer | umgesetzt |
| Marktkatalog | `market_source_review` Prüfung einer Marktquelle | Versicherer | umgesetzt |
| Marktkatalog | `market_capture` Erfassung eines Marktprodukts | Versicherer | umgesetzt |
| Marktkatalog | `market_fetch` Abruf einer Marktquelle | Versicherer | umgesetzt |
| Marktkatalog | `market_register_import` Übernahme des Versichererverzeichnisses | Versicherer | umgesetzt |
| Marktkatalog | `market_provider_import` Übernahme der Anbieter und Fundstellen | Versicherer | umgesetzt |
| Marktkatalog | `market_page_registration` Eintrag der Seite eines Marktprodukts | Versicherer | umgesetzt |
| Marktkatalog | `market_page_check` Bestätigung einer geprüften Seite | Versicherer | umgesetzt |
| Marktkatalog | `market_place_registration` Eintrag der Quellen aus den Fundstellen | Versicherer | umgesetzt |
| Marktkatalog | `market_tariff_recognition` Erkennung von Tarifen auf einer Produktseite | Versicherer | umgesetzt |
| Marktkatalog | `market_tariff_decision` Entscheidung über einen Tarifvorschlag | Versicherer | umgesetzt |
| Marktkatalog | `market_provider_link` Verknüpfung eines Marktprodukts mit dem Anbieter | Versicherer | umgesetzt |
| Produktentwicklung | `claim_sample_creation` Erzeugung von Schäden für Auswertungen | Versicherer | umgesetzt |
| Produktentwicklung | `benefit_idea` Eintrag einer Leistungsidee | Versicherer | umgesetzt |
| Produktentwicklung | `benefit_simulation` As-if-Auswertung einer Leistungsidee | Versicherer | umgesetzt |
| Produktentwicklung | `tariff_sample_creation` Erzeugung künstlicher Tarife | Versicherer | umgesetzt |
| Produktentwicklung | `benefit_price_estimation` Schätzung des Preises je Leistung | Versicherer | umgesetzt |
| Produktentwicklung | `product_dossier_save` Unterlagen zur Produktfreigabe speichern | Versicherer | umgesetzt |
| Produktentwicklung | `product_opinion` Stellung zum Tarif nehmen | Versicherer | umgesetzt |
| Produktentwicklung | `product_sale_stop` Verkauf einer Produktversion anhalten | Versicherer | umgesetzt |
| Produktentwicklung | `product_metrics` Kennzahlen eines Produkts berechnen | Versicherer | umgesetzt |
| Recht und Aufsicht | `compliance_assessment` Beispielprüfung gegen Rechtsregeln | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_source_update` Abruf einer Rechtsquelle | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_fetch_rate_change` Abfragerate einer Rechtsquelle ändern | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_decision_withdrawal` Rückruf einer Entscheidung durch die Quelle | Versicherer | umgesetzt |
| Recht und Aufsicht | `position_classification` Einordnung einer Aufsichtsposition | Versicherer | umgesetzt |
| Recht und Aufsicht | `position_classification_release` Freigabe einer Einordnung | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_interpretation_proposal` Vorschlag einer Interpretation | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_interpretation_release` Freigabe einer Interpretation | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_interpretation_rejection` Ablehnung einer Interpretation | Versicherer | umgesetzt |
| Recht und Aufsicht | `process_draft` Beschreibung eines angedachten Prozesses | Versicherer | umgesetzt |
| Recht und Aufsicht | `compliance_review` Prüfauftrag zu einem Prozess | Versicherer | umgesetzt |
| Recht und Aufsicht | `compliance_finding_proposal` Vorschlag eines Prüfbefunds | Versicherer | umgesetzt |
| Recht und Aufsicht | `compliance_approval` Freigabe eines Prüfbefunds | Versicherer | umgesetzt |
| Recht und Aufsicht | `compliance_rejection` Zurückweisung eines Prüfbefunds | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_opinion_proposal` Übernahme eines Gutachtens zur Automatisierung | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_opinion_release` Freigabe eines Gutachtens | Versicherer | umgesetzt |
| Recht und Aufsicht | `legal_opinion_rejection` Ablehnung eines Gutachtens | Versicherer | umgesetzt |
| Recht und Aufsicht | `decision_reason_proposal` Vorschlag einer [Begründung](../schaden/fallaufbereitung-begruendungen.md) | Versicherer | umgesetzt |
| Recht und Aufsicht | `decision_reason_release` Freigabe einer Begründung | Versicherer | umgesetzt |
| Recht und Aufsicht | `decision_reason_rejection` Ablehnung einer Begründung | Versicherer | umgesetzt |
| Recht und Aufsicht | `decision_reason_retirement` Außerkraftsetzen einer Begründung | Versicherer | umgesetzt |
| Recht und Aufsicht | `reason_gap_dismissal` Abschluss eines Freitexts ohne neuen Eintrag | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_owner_assignment` Zuständige für einen automatischen Ablauf, siehe [Aufsicht](aufsicht-automatik.md) | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_pause` Automatischen Ablauf anhalten | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_resume` Automatischen Ablauf fortsetzen | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_rule_release` Freigabe einer neuen Regelversion | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_sample_draw` Stichprobe aus automatischen Entscheidungen | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_sample_review` Prüfung einer Stichprobe | Versicherer | umgesetzt |
| Recht und Aufsicht | `automation_report` Monatsbericht für die Geschäftsleitung | Versicherer | umgesetzt |
| Recht und Aufsicht | `worklist_deputy_assignment` Vertretung für den Arbeitskorb, siehe [Arbeitskorb](arbeitskorb.md) | Versicherer | umgesetzt |
| Recht und Aufsicht | `worklist_reminder` Erinnerung an eine nahe Frist | Versicherer | umgesetzt |
| Recht und Aufsicht | `ai_switch_change` KI-Modelle ein- oder ausschalten, siehe [Modellzugang](../ki/modellzugang.md#schalter) | Versicherer | umgesetzt |
| Recht und Aufsicht | `ai_budget_change` Monatsbudget für externe KI ändern | Versicherer | umgesetzt |
| Recht und Aufsicht | `ai_path_release`, `ai_path_revocation` Externen KI-Weg freigeben oder widerrufen, siehe [Modellzugang](../ki/modellzugang.md#wege-freigeben) | Versicherer | umgesetzt |
| Recht und Aufsicht | `ai_model_release`, `ai_model_revocation` Modell für eine Anwendung freigeben oder widerrufen, siehe [Modellzugang](../ki/modellzugang.md#messen-und-freigeben) | Versicherer | umgesetzt |
| Recht und Aufsicht | `ai_assignment_change` Modell einer KI-Anwendung zuordnen, siehe [Modellzugang](../ki/modellzugang.md#modelle-zuordnen) | Versicherer | umgesetzt |
| Recht und Aufsicht | `cross_test_run` [Modelle prüfen Modelle](../ki/ki-agent.md#modelle-prüfen-modelle) | Versicherer | umgesetzt |
| Recht und Aufsicht | `cross_test_verdict` Erzeugten Testfall beurteilen | Versicherer | umgesetzt |
| Recht und Aufsicht | `cross_test_adoption` Erzeugte Testfälle in den Fallbestand übernehmen oder zurückziehen | Versicherer | umgesetzt |
| Recht und Aufsicht | `agent_order` Auftrag an den KI-Agenten | Versicherer | umgesetzt |
| Recht und Aufsicht | `agent_run` Lauf des KI-Agenten | Versicherer | umgesetzt |
| Recht und Aufsicht | `model_check` Messung eines Sprachmodells | Versicherer | umgesetzt |
| Recht und Aufsicht | `prediction_set_creation` Fallsammlung für die Urteilsvorhersage | Versicherer | umgesetzt |
| Recht und Aufsicht | `model_prediction` Urteilsvorhersage durch ein Sprachmodell | Versicherer | umgesetzt |
| Recht und Aufsicht | `sanctions_list_update` Abruf der [Sanktionsliste](../zahlung/zahlungsverkehr.md#sanktionsprüfung) | Versicherer | umgesetzt |
| Recht und Aufsicht | `sanctions_screening` Abgleich mit der Sanktionsliste | Versicherer | umgesetzt |
| Recht und Aufsicht | `sanctions_hit_decision` Klärung eines Sanktionstreffers | Versicherer | umgesetzt |
| Recht und Aufsicht | `sanctions_report_submission` Meldung eines Sanktionstreffers eintragen | Versicherer | umgesetzt |
| Recht und Aufsicht | `supervisory_report_draft` Entwurf eines [Quartalsberichts](../recht/quartalsbericht.md) | Versicherer | umgesetzt |
| Recht und Aufsicht | `supervisory_report_approval` Freigabe eines Quartalsberichts | Versicherer | umgesetzt |
| Recht und Aufsicht | `supervisory_report_return` Rückgabe eines Quartalsberichts | Versicherer | umgesetzt |
| Recht und Aufsicht | `board_resolution_proposal` Beschluss vorlegen | Versicherer | umgesetzt |
| Recht und Aufsicht | `board_resolution_vote` Über einen Beschluss abstimmen | Versicherer | umgesetzt |
| Recht und Aufsicht | `key_function_notice` Anzeige eines Wechsels eintragen | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_report` Vorfall melden | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_detection` Vorfall automatisch erkennen | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_assessment` Vorfall einstufen | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_measure` Maßnahme zu einem Vorfall festhalten | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_submission` Abgabe einer Meldung eintragen | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_customer_notice` Kunden über einen Vorfall unterrichten | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_notice_waiver` Auf die Unterrichtung verzichten | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_reminder` An eine Meldefrist erinnern | Versicherer | umgesetzt |
| Recht und Aufsicht | `incident_closure` Vorfall abschließen | Versicherer | umgesetzt |
| Recht und Aufsicht | `backup_creation` Daten sichern | Versicherer | umgesetzt |
| Recht und Aufsicht | `backup_test` Sicherung zur Probe wiederherstellen | Versicherer | umgesetzt |
| Recht und Aufsicht | `backup_expiry` Sicherung löschen | Versicherer | umgesetzt |
| Recht und Aufsicht | `system_register_update` Systemverzeichnis aktualisieren | Versicherer | umgesetzt |
| Recht und Aufsicht | `provider_assessment` Dienstleister einstufen | Versicherer | umgesetzt |
| Recht und Aufsicht | `privacy_record_save` Datenschutz-Nachweis speichern | Versicherer | umgesetzt |
| Recht und Aufsicht | `privacy_advice` Rat des Datenschutzes festhalten | Versicherer | umgesetzt |
| Kunde und Datenschutz | `death_report_intake` [Online-Meldung eines Todesfalls](../kunden/todesfall.md#online-meldung) | Dritter | umgesetzt |
| Kunde und Datenschutz | `death_report_certificate` Sterbeurkunde zur Online-Meldung | Dritter | umgesetzt |
| Kunde und Datenschutz | `death_report_dismissal` Online-Meldung zurückweisen | Versicherer | umgesetzt |
| Kunde und Datenschutz | `death_report_confirmation` Online-Meldung durch Erfassung erledigen | Versicherer | umgesetzt |

Voraussetzungen, Folgen und Pfade stehen in `general_events.py` und in der Webapp.

## Zustände und Pfade

| Gegenstand | Zustände |
| --- | --- |
| `application` Antrag | `none`, `unassigned`, `identity_review`, `accepted`, `rejected`, `issued`, `revoked` |
| `contract` Vertrag | `none`, `active`, `expiring`, `cancelled_customer`, `cancelled_insurer`, `ended_death`, `revoked` |
| `payment_frequency` Zahlweise | `none`, `yearly`, `quarterly`, `monthly` |
| `mandate` Lastschriftmandat | `none`, `active`, `suspended`, `ended` |
| `dunning` Mahnungen | `enabled`, `paused` |
| `portal_access` Portalzugang | `open`, `locked` |
| `mail_hints` Hinweise per E-Mail | `on`, `off` |
| `instant_decision` Sofortbearbeitung durch KI | `off`, `on` |
| `mail_address` E-Mail-Adresse | `unconfirmed`, `confirmed`, `undeliverable` |
| `receipt` Zugang der letzten Mahnung | `none`, `proven` |
| `product_analysis` Auswertung der Produktentwicklung | `none`, `stored` |
| `product_dossier` Unterlagen zur Produktfreigabe | `none`, `saved`, `advised` |
| `product_stop` Verkaufsstopp | `none`, `stopped` |
| `product_metrics` Kennzahlen eines Produkts | `none`, `normal`, `deviating` |
| `disclosure_case` Fall zu falschen Angaben oder Gefahrerhöhung | `none`, `hearing`, `decision`, `signature`, `closed` |
| `mail_notice` Hinweis auf neue Post | `none`, `sent`, `failed` |
| `conversation` Anliegen im Postfach | `none`, `waiting`, `replied`, `closed` |
| `attachment` Datei | `none`, `pending`, `released`, `blocked` |
| `dispute` Einspruch | `none`, `open`, `waiting`, `withdrawn`, `granted`, `partly_granted`, `rejected`, `settled` |
| `proceeding` Verfahren außerhalb des Hauses | `none`, `running`, `decided`, `effective`, `provisional`, `ended` |
| `recovery` Forderungssache | `none`, `open`, `approved`, `filed`, `completed`, `rejected`, `withdrawn`, `lapsed` |
| `proceeding_deadline` Frist in einem Verfahren | `none`, `unconfirmed`, `confirmed`, `missed`, `completed`, `cancelled` |
| `withdrawal` Widerrufserklärung | `none`, `pending`, `unmatched`, `accepted`, `rejected`, `repeated` |
| `refund` Erstattung nach Widerruf | `none`, `account_missing`, `ordered`, `paid`, `settled` |
| `claim_item` Teilschaden | `none`, `reported`, `in_review`, `payable`, `reclaim`, `closed` |
| `annuity` Rente nach einem Personenschaden | `none`, `proposed`, `rejected`, `running`, `ended` |
| `health_staff` Zulassung für Gesundheitsakten | `none`, `admitted`, `ended` |
| `health_case` Gesundheitsakte | `none`, `open` |
| `health_consent` Einwilligung in die Erhebung von Gesundheitsdaten | `none`, `valid`, `withdrawn` |
| `expert` Sachverständige Stelle | `none`, `admitted`, `ended` |
| `expert_commission` Auftrag für ein Gutachten | `none`, `commissioned`, `report`, `withdrawn` |
| `hint_fact` Tatsache, nach der die Regel Auffälligkeiten sucht | `on`, `off` |
| `claim_party` Weiterer Beteiligter an einem Schaden | `none`, `known` |
| `recourse` Rückgriff bei einem Dritten | `none`, `open`, `demanded`, `disputed`, `settled`, `dropped` |
| `claim_payment` Schadenzahlung | `none`, `pending`, `approved`, `rejected`, `outdated` |

Die Zustände der übrigen Gegenstände, etwa Angebot, Kundendatensatz, Rechnung, Dokumentenversand oder Konto, stehen in `states.py` und je Grafik unter „Bedeutung der Zustände“.

Ein Pfadschlüssel besteht aus Startzustand, Vorfall und Endzustand, zum Beispiel `contract.active>policyholder_death>contract.ended_death`. Ein Vorfall kann mehrere Gegenstände betreffen. Bleibt der Zustand gleich, etwa beim Tarifwechsel, steht das ebenfalls als Pfad im Katalog.

Führt ein Vorfall denselben Startzustand zu mehreren Endzuständen, braucht jeder dieser Pfade eine eigene Bedingung, zum Beispiel „Annahmeregeln und Vertragsgrenze erfüllt“ und „Annahmeregeln oder Vertragsgrenze nicht erfüllt“. Sonst lädt der Katalog nicht.

Die Pfade zeigen, was möglich ist. Ob ein Vorgang im Einzelfall zulässig ist, entscheiden weiter Fristen und Voraussetzungen. Zustände werden aus den gespeicherten Daten abgeleitet und nicht zusätzlich gespeichert. Der Zustand eines Vertrags folgt dem erfassten Ende, auch wenn es noch bevorsteht.

Im technischen Arbeitsplatz stehen die Vorgänge unter **Prozesswege** als Kacheln je Bereich. Jede Prozessansicht nennt ihre eigenen Vorgänge. **Vorgangskatalog** (`/technik#/processes/vorgaenge`) zeigt alle Pfade je Gegenstand, `/technik#/processes/vorgaenge/{code}` einen Vorgang mit Voraussetzungen und Folgen. Die Daten liefert `GET /api/technical/business-events`. Produktversionen mit gleichem Katalog sind zusammengefasst, `general` enthält die übergreifenden Vorgänge.

In der Grafik hat jeder Vorgang je Gegenstand genau eine Kachel. Seine Ausgänge stehen an den Verbindern zu den Endzuständen:

`Identität offen → Klärung der Kundenidentität → Annahmeregeln und Vertragsgrenze erfüllt → Angenommen`

Hat ein Ausgang keine Bedingung und gilt nur für einen Teil der Startzustände, nennt der Verbinder diese, etwa „Aus „Aktiv““. Beim Zeigen auf einen Zustand, Vorgang oder Ausgang hebt die Grafik nur die möglichen Pfade hervor.

Jeder Zustand hat eine eigene Seite, `/technik#/processes/vorgaenge/zustand/{gegenstand}.{zustand}`, zum Beispiel `application.identity_review`. Sie ist aus Grafiken, Pfadtabellen und „Bedeutung der Zustände“ erreichbar und zeigt getrennt:

- Vorgänge, die in den Zustand führen
- Vorgänge, die aus ihm herausführen
- Vorgänge, bei denen er bleibt
- alle verbundenen Prozesse mit Richtung. Vorgänge ohne eigene Prozessansicht stehen dort mit ihren Auslösern.

Von dort lässt sich Zustand für Zustand weitergehen. Weichen Produktversionen an einem Zustand voneinander ab, steht jede für sich.

## Neuen Vorfall ergänzen

1. Fehlende Folge in `CONSEQUENCES` beschreiben und in `HANDLERS` umsetzen.
2. Vorfall mit seinen Zustandsübergängen im Spartenkatalog definieren und die Katalogversion erhöhen. Fehlende Zustände in `states.py` ergänzen.
3. Vorfall im Produkt auswählen, abweichende Fristen oder Folgen als Ersatz angeben. Bei Widerruf und Kündigung gelten die [gesetzlichen Mindestanforderungen](../recht/gesetzliche-mindestfristen.md).
4. Bewegt der Vorfall den Vertrag, den Änderungsschlüssel ergänzen.
5. Tests, Datenbankspezifikation und diese Tabelle ergänzen. `tests/state_observer.py` prüft die Pfade beim Ausführen.
6. Route oder Tageslauf in `event_catalog.py` dem Vorgang zuordnen.

Ein übergreifender Vorgang steht nur in `general_events.py`. Seine Pfade durchläuft `tests/test_vorgangspfade_allgemein.py`, dort wird er unter `codes` eingetragen.

## Architekturentscheidung

Regeln stehen im Produktmodul, die Ausführung in der Datenbankschicht. So bleibt der Katalog ohne Datenbank prüfbar. Der Katalog ist Code und keine Pflegeoberfläche, wie die übrigen Produktregeln. Ein Vorgang folgt dem Katalog der Produktversion, die der Vertrag an diesem Tag hat, siehe [Tarifwechsel](../vertrag/tarifwechsel.md). Die bestehenden Produktversionen `demo-1` und `demo-2` wurden um den Katalog ergänzt, ihre Tarife und Kundenfristen sind unverändert.

**Zwei Teile:** Ein Vorgang gehört in den Produktkatalog, wenn er einen Vertrag oder Schaden bewegt und eine Sparte andere Folgen festlegen könnte. Zahlungen, Datenschutz, Versand und Konten hängen nicht vom Tarif ab. Sie im Produkt zu führen, würde sie je Version wiederholen. Ihre Abläufe behalten eigene Transaktionen, etwa je Dokument oder je Löscheintrag. Eine gemeinsame Ausführung wie bei den Vertragsfolgen würde diese Trennung aufheben. Der Test in `test_vorgangspfade_allgemein.py` hält Beschreibung und Verhalten zusammen.

## Grenzen

- Bei übergreifenden Vorgängen steuert der Katalog die Folgen nicht. Eine Änderung dort ändert den Ablauf nicht.
- Übergänge ohne eigenen Vorgang stehen als Hinweis am Gegenstand, etwa der Ablauf eines Angebots oder einer Sitzung.
- Folgewirkungen auf andere Gegenstände stehen ebenfalls als Hinweis. Beispiel: Eine Gutschrift aus einer Vertragsänderung kann eine Rechnung ausgleichen.
- Die Beispielprüfung gegen Rechtsregeln speichert nichts. Ihr Pfad ist deshalb nicht durch einen Zustandsvergleich geprüft.
- Fristen der Kundenkündigung stehen weiter in den [Produktfristen](../zahlung/widerruf-fristen.md), ihre Gründe im [Gründekatalog](../vertrag/beendigungsgruende.md).
