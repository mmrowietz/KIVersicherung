# Gutachten zur Automatisierung

Stand 1. Januar 2027. **Status: Schritte 40 bis 43 umgesetzt. Alle 62 Gutachten sind geschrieben, keines ist freigegeben.** Eintrag `AP-44` im [Projektstand](../projektstand.md), Schritte 40 bis 43.

## Ziel

Vorgabe: Alle Systeme arbeiten ohne menschliches Eingreifen, soweit das Gesetz es erlaubt. Verlangt es einen Menschen, soll er nur so viel tun müssen wie nötig. Zu jedem vorhandenen und jedem noch fehlenden versicherungstypischen Prozess klärt ein Gutachten:

1. Schreibt das Gesetz einen Menschen vor, und an welcher Stelle?
2. Was ist das Mindeste, das dieser Mensch tun muss, damit die Pflicht wirksam erfüllt ist?
3. Was darf ohne ihn laufen, und unter welchen Bedingungen?

Die Gutachten schreibt Claude. **Sie sind keine Rechtsberatung und tragen den Vermerk „KI-erstellt, nicht juristisch geprüft“.** Sie schalten keine Automatisierung frei.

## Ausgangslage

| Befund | Zahl |
| --- | ---: |
| Vorgänge im Katalog bei der Planung, davon 4 geplant | 199 |
| Aufgaben mit Mitarbeitenden, mit kurzer Einschätzung | 38 |
| Davon rechtlicher Zwang ungeklärt | 9 |
| Rechtsakte in der lokalen Rechtsdatenbank bei der Planung | 19 |
| Freigegebene Interpretationen und Befunde | 0 |

Die vorhandene [Mitarbeiterbeteiligung](../kunden/mitarbeit-automatisierung.md) enthält je Aufgabe nur wenige Sätze ohne Herleitung. Vorgänge ohne Mitarbeitende hat sie nicht bewertet, obwohl gerade dort ein Mensch fehlen könnte.

## Zuschnitt

**72 Gutachten:** 3 Grundlagen, 44 zu vorhandenen und 25 zu fehlenden Prozessen. Ein Gutachten umfasst Vorgänge mit derselben Rechtsfrage und stuft jeden davon einzeln ein. Mit den drei Vorgängen der Gutachten selbst (B31), dem Rücktritt (B10), den beiden zum Abschlag (B17) und der Einwilligung in die Sofortbearbeitung (B15) und der Pflege der Begründungen (B31) waren es 211. Seit Schritt 47 beschreibt B33 die [Aufsicht über automatische Abläufe](../betrieb/aufsicht-automatik.md), seit Schritt 51 B34 den [Abgleich mit Sanktionslisten](../zahlung/zahlungsverkehr.md#sanktionsprüfung). Seit den Schritten 74 und 75 beschreiben B35 und B36 [Beschlüsse und Schlüsselfunktionen](../betrieb/schluesselfunktionen.md) sowie [Vorfälle und Datenpannen](../betrieb/vorfaelle.md), seit Schritt 76 B37 den [IT-Betrieb](../betrieb/it-betrieb.md), seit Schritt 79 B40 und B41 [falsche Angaben und den Wegfall des Risikos](../vertrag/anzeigepflicht.md), seit Schritt 80 B42 und B43 [Personenschäden, Renten und Sachverständige](../schaden/personenschaeden-renten.md), seit Schritt 81 B44 den [Rückgriff bei Dritten](../schaden/rueckgriff.md), seit Schritt 77 B38 die [Datenschutz-Nachweise](datenschutz-nachweise.md), seit Schritt 78 B39 die [Produktfreigabe](../vertrag/produktfreigabe.md). So viele Einzelgutachten würden sich größtenteils wiederholen.

### Grundlagen

Die übrigen Gutachten verweisen darauf und behandeln nur, was beim jeweiligen Prozess anders ist.

| Nr. | Gegenstand | Kern |
| --- | --- | --- |
| G1 | Automatisierte Entscheidungen über Kunden | Art. 22 DSGVO, § 37 BDSG, wirksames Eingreifen, Information |
| G2 | Verantwortung und Kontrolle im Versicherungsunternehmen | §§ 23 bis 32 VAG, Rundschreiben der BaFin, Aufsicht über automatische Abläufe |
| G3 | Einsatz von KI | KI-Verordnung, KI-MIG, menschliche Aufsicht, Abgrenzung zu festen Regeln |

### Vorhandene Prozesse

| Nr. | Prozess | Vorgänge | Umfasst |
| --- | --- | ---: | --- |
| B1 | Angebot, Antrag und Annahmeentscheidung | 13 | `premium_calculation`, `offer_creation`, `offer_acceptance`, `application_information`, `application_submission`, `application_assessment`, `inquiry_closure`, `application_refusal`, `application_rejection`, `contract_issue`, `start_confirmation_request`, `start_confirmation`, `start_confirmation_expiry` |
| B2 | Identität und Zuordnung von Kunden | 8 | `identity_resolution`, `identity_match`, `identity_proof_request`, `identity_proof_result`, `identity_proof_expiry`, `application_assignment`, `customer_merge`, `customer_merge_reversal` |
| B3 | Widerruf und Rücknahme des Antrags | 4 | `application_withdrawal`, `withdrawal_declaration`, `withdrawal_supplement`, `withdrawal_check` |
| B4 | Kundendaten und Vertragsdaten ändern | 9 | `customer_change`, `address_change`, `household_change`, `birth_date_correction`, `birth_date_preview`, `payment_frequency_change`, `mandate_grant`, `mandate_revocation`, `tariff_change` |
| B5 | Versicherungsnehmer wechseln | 8 | `policyholder_change`, `policy_transfer_invitation`, `policy_transfer_consent`, `policy_transfer_review_request`, `policy_transfer_decision`, `policy_transfer_withdrawal`, `policy_transfer_expiry`, `policy_transfer_execution` |
| B6 | Todesfall | 7 | `policyholder_death`, `policyholder_death_continuation`, `policyholder_death_retraction`, `death_report_intake`, `death_report_certificate`, `death_report_dismissal`, `death_report_confirmation` |
| B7 | Beiträge im Bestand anpassen | 5 | `premium_adjustment`, `premium_adjustment_reversal`, `adjustment_preview`, `adjustment_approval`, `adjustment_rejection` |
| B8 | Verlängerung und Ablauf | 2 | `contract_renewal`, `nonrenewal_proposal` |
| B9 | Kündigung durch den Kunden | 4 | `customer_cancellation`, `customer_after_claim`, `special_cancellation`, `cancellation_withdrawal` |
| B10 | Kündigung wegen Zahlungsverzugs | 5 | `payment_default`, `first_premium_rescission`, `payment_default_cure`, `termination_proposal`, `termination_proposal_rejection` |
| B11 | Ordentliche Kündigung und Kündigung nach Schaden durch den Versicherer | 2 | `insurer_ordinary`, `insurer_after_claim` |
| B12 | Rechnung, Zahlung und Guthaben | 13 | `invoice_creation`, `payment_receipt`, `payment_reversal`, `payment_payout`, `refund_order`, `refund_account`, `refund_payout`, `bank_statement_import`, `bank_entry_assignment`, `bank_entry_resolution`, `bank_entry_return`, `bank_reconciliation`, `bank_deviation_clearance` |
| B13 | Mahnung, Mahnsperre und Erlass | 5 | `dunning_notice`, `dunning_hold_placement`, `dunning_hold_release`, `payment_deferral`, `invoice_waiver` |
| B14 | Offene Forderungen gerichtlich geltend machen | 6 | `recovery_proposal`, `recovery_approval`, `recovery_rejection`, `recovery_withdrawal`, `recovery_lapse`, `recovery_filing` |
| B15 | Schaden melden und ergänzen | 9 | `claim_report`, `claim_item_report`, `claim_reassignment`, `claim_supplement`, `claim_note`, `claim_dialogue_answer`, `claim_dialogue_completion`, `instant_decision_change`, `claim_demand` |
| B16 | Schaden prüfen und Deckung bestimmen | 8 | `claim_review`, `claim_coverage_assignment`, `claim_analysis`, `claim_analysis_review`, `claim_hint_review`, `claim_hint_deletion`, `claim_hint_scan`, `claim_hint_switch` |
| B17 | Über den Schaden entscheiden | 4 | `claim_decision`, `claim_advance_request`, `claim_advance_decision`, `claim_grant_check` |
| B18 | Schaden bezahlen und zurückfordern | 5 | `claim_payment_proposal`, `claim_payment_approval`, `claim_payment_rejection`, `claim_repayment`, `claim_reclaim_waiver` |
| B19 | Klagen gegen Kunden abwehren | 1 | `claim_defence` |
| B20 | Einsprüche und Beschwerden | 9 | `dispute_filing`, `dispute_supplement`, `dispute_withdrawal`, `dispute_assignment`, `dispute_question`, `dispute_interim_notice`, `dispute_assessment`, `dispute_decision`, `dispute_supervision` |
| B21 | Verfahren vor Schlichtung, Aufsicht und Gericht | 13 | `proceeding_opening`, `proceeding_note`, `proceeding_assignment`, `proceeding_result`, `proceeding_effect`, `proceeding_implementation`, `proceeding_appeal`, `proceeding_cost`, `proceeding_supervision`, `deadline_entry`, `deadline_confirmation`, `deadline_completion`, `deadline_cancellation`, `proceeding_letter`, `letter_reading`, `proceeding_letter_check` |
| B22 | Nachrichten, Dateien und Versand | 19 | `customer_message`, `insurer_message`, `mail_preference_change`, `mail_code_request`, `mail_confirmation`, `conversation_reading`, `conversation_note`, `conversation_assignment`, `conversation_closure`, `conversation_supervision`, `file_upload`, `file_check`, `document_delivery`, `mail_notice`, `mail_return`, `delivery_retry`, `delivery_closure`, `receipt_proof`, `document_opening`, `conversation_review`, `message_triage`, `message_answer` |
| B23 | Datenauskunft, Löschung und Einschränkung | 9 | `customer_disclosure`, `erasure_request`, `erasure_hold_placement`, `erasure_hold_release`, `erasure_preview`, `erasure_approval`, `erasure_rejection`, `processing_restriction`, `processing_release` |
| B24 | Ereignisse auswerten und Prüfliste | 3 | `event_evaluation`, `event_review_closure`, `event_document_reissue` |
| B25 | Portalzugang und Anmeldung | 12 | `login`, `logout`, `password_change`, `second_factor_setup`, `second_factor_check`, `portal_invitation`, `portal_code_request`, `portal_activation`, `portal_code_expiry`, `portal_contract_link`, `portal_confirmation_request`, `portal_confirmation` |
| B26 | Konten und Rechte der Mitarbeitenden | 10 | `personnel_import`, `account_creation`, `account_role_change`, `account_right_request`, `account_right_grant`, `account_disabling`, `account_enabling`, `password_reset`, `second_factor_reset_request`, `second_factor_reset` |
| B27 | Experimente mit Kunden | 13 | `element_catalogue_release`, `experiment_registration`, `experiment_approval`, `experiment_kind_approval`, `experiment_kind_revocation`, `experiment_start`, `experiment_shutdown`, `experiment_end`, `experiment_evaluation`, `experiment_assignment`, `experience_observation`, `experiment_objection`, `experiment_data_deletion` |
| B28 | Marktbeobachtung und Abruf fremder Seiten | 12 | `market_source_registration`, `market_source_review`, `market_capture`, `market_fetch`, `market_register_import`, `market_provider_import`, `market_page_registration`, `market_page_check`, `market_place_registration`, `market_tariff_recognition`, `market_tariff_decision`, `market_provider_link` |
| B29 | Produktentwicklung und Preisermittlung | 5 | `claim_sample_creation`, `benefit_idea`, `benefit_simulation`, `tariff_sample_creation`, `benefit_price_estimation` |
| B30 | Recht beobachten und auslegen | 8 | `legal_source_update`, `legal_fetch_rate_change`, `legal_decision_withdrawal`, `position_classification`, `position_classification_release`, `legal_interpretation_proposal`, `legal_interpretation_release`, `legal_interpretation_rejection` |
| B31 | Prozesse und Begründungen rechtlich prüfen, auch mit KI | 21 | `compliance_assessment`, `process_draft`, `compliance_review`, `compliance_finding_proposal`, `compliance_approval`, `compliance_rejection`, `agent_order`, `agent_run`, `model_check`, `prediction_set_creation`, `model_prediction`, `cross_test_run`, `cross_test_verdict`, `legal_opinion_proposal`, `legal_opinion_release`, `legal_opinion_rejection`, `decision_reason_proposal`, `decision_reason_release`, `decision_reason_rejection`, `decision_reason_retirement`, `reason_gap_dismissal` |
| B32 | Berichte an die Aufsicht | 3 | `supervisory_report_draft`, `supervisory_report_approval`, `supervisory_report_return` |
| B33 | Automatische Abläufe beaufsichtigen | 14 | `automation_owner_assignment`, `automation_pause`, `automation_resume`, `automation_rule_release`, `automation_sample_draw`, `automation_sample_review`, `automation_report`, `worklist_deputy_assignment`, `worklist_reminder`, `ai_switch_change`, `ai_budget_change`, `ai_path_release`, `ai_path_revocation`, `ai_assignment_change` |
| B34 | Sanktionslisten abgleichen und Treffer klären | 4 | `sanctions_list_update`, `sanctions_screening`, `sanctions_hit_decision`, `sanctions_report_submission` |
| B35 | Beschlüsse fassen und Schlüsselfunktionen besetzen | 3 | `board_resolution_proposal`, `board_resolution_vote`, `key_function_notice` |
| B36 | IT-Vorfälle und Datenpannen behandeln | 9 | `incident_report`, `incident_detection`, `incident_assessment`, `incident_measure`, `incident_submission`, `incident_customer_notice`, `incident_notice_waiver`, `incident_reminder`, `incident_closure` |
| B37 | Daten sichern, Systeme erfassen und Dienstleister einstufen | 5 | `backup_creation`, `backup_test`, `backup_expiry`, `system_register_update`, `provider_assessment` |
| B38 | Datenschutz-Nachweise führen und bestätigen | 2 | `privacy_record_save`, `privacy_advice` |
| B39 | Produkte und Tarife freigeben, überwachen und anhalten | 4 | `product_dossier_save`, `product_opinion`, `product_sale_stop`, `product_metrics` |
| B40 | Falsche Angaben und Gefahrerhöhung | 10 | `disclosure_case_opening`, `disclosure_answer`, `disclosure_decision`, `disclosure_dispatch`, `disclosure_expiry`, `disclosure_rescission`, `disclosure_contest`, `disclosure_termination`, `risk_increase_termination`, `disclosure_adjustment` |
| B41 | Wegfall des Risikos, doppelte Versicherung und Kündigung nach einer Anpassung | 3 | `customer_after_disclosure`, `risk_lapsed`, `double_insurance` |
| B42 | Personenschäden: Gesundheitsakte, Einwilligung, Großschaden und Rente | 13 | `health_staff_admission`, `health_case_opening`, `health_entry`, `health_member_change`, `health_consent_record`, `health_consent_withdrawal`, `health_document`, `annuity_proposal`, `annuity_change`, `annuity_reserve`, `annuity_decision`, `annuity_payment`, `annuity_review` |
| B43 | Sachverständige zulassen, beauftragen und bezahlen | 5 | `expert_admission`, `expert_ending`, `expert_commissioning`, `expert_result`, `expert_invoice` |
| B44 | Rückgriff bei Dritten nach einer Schadenzahlung | 6 | `claim_party_report`, `recourse_check`, `recourse_demand`, `recourse_drop`, `recourse_answer`, `recourse_receipt` |

### Fehlende versicherungstypische Prozesse

Umfang: Schaden- und Unfallversicherer mit Privathaftpflicht. Leben, Kranken und Kfz fehlen, weil vorerst keine weitere Sparte geplant ist. Die Startpunkte stammen aus der Planung, maßgeblich sind die Vorschriften im Gutachten. Mit `*` markierte fehlten bei der Planung in der Rechtsdatenbank. Was Schritt 40 ergänzt hat, steht unter [Neue Gesetze](#neue-gesetze).

| Nr. | Prozess | Startpunkt |
| --- | --- | --- |
| N1 | Produktfreigabe und Überwachung der Produkte | § 23 VAG, IDD |
| N2 | Tarifkalkulation und Zeichnungsrichtlinien | § 31 VAG |
| N3 | Beratung und Vertrieb, auch durch einen Chatbot | §§ 6, 7 VVG, KI-Verordnung |
| N4 | Vermittler anbinden, beaufsichtigen und vergüten | §§ 48 ff. VAG, §§ 59 ff. VVG |
| N5 | Falsche Angaben, Gefahrerhöhung, Rücktritt und Anfechtung | §§ 19 bis 27, 37 VVG |
| N6 | Wegfall des Risikos und mehrfache Versicherung | §§ 78 bis 80 VVG |
| N7 | Rückgriff bei Dritten nach einer Zahlung | § 86 VVG |
| N8 | Sachverständige und Dienstleister im Schaden steuern | § 32 VAG, Art. 28 DSGVO |
| N9 | Personenschäden, Renten und Großschäden | §§ 842 ff. BGB, Art. 9 DSGVO |
| N10 | Betrugserkennung | Art. 6, 22 DSGVO, KI-Verordnung |
| N11 | Sanktionslisten und Geldwäsche | EU-Sanktionsverordnungen*, GwG* |
| N12 | Schadenreserven und versicherungstechnische Rückstellungen | §§ 75 ff. VAG, RechVersV |
| N13 | Rückversicherung | § 23 VAG, Solvency II |
| N14 | Kapitalanlage und Liquidität | § 124 VAG |
| N15 | Buchhaltung, Jahresabschluss und Ertragsteuern | HGB*, AO*, RechVersV |
| N16 | Versicherungsteuer anmelden und abführen | VersStG, AO* |
| N17 | Solvabilität, eigene Risikobeurteilung und Meldungen | §§ 27, 89 ff. VAG |
| N18 | Geschäftsleitung und Schlüsselfunktionen | §§ 23 bis 31 VAG |
| N19 | Ausgliederung und Dienstleister | § 32 VAG, DORA |
| N20 | IT-Betrieb, Vorfälle und Notfälle | DORA |
| N21 | Datenpannen, Folgenabschätzung und Datenschutzbeauftragte | Art. 33 bis 39 DSGVO, BDSG |
| N22 | KI-Systeme einführen und überwachen | KI-Verordnung, KI-MIG |
| N23 | Hinweise von Beschäftigten | HinSchG* |
| N24 | Werbung, Einwilligung und Kundenbindung | UWG*, Art. 6, 7, 21 DSGVO |
| N25 | Aufbewahrung und Archiv | HGB*, AO*, DSGVO |

## Aufbau eines Gutachtens

| Abschnitt | Inhalt |
| --- | --- |
| Frage | Eine konkrete Rechtsfrage zum Prozess |
| Kurzantwort | Einstufung und Mindestbeitrag des Menschen in wenigen Sätzen |
| Sachverhalt | Heutiger Ablauf aus dem Vorgangskatalog, bei fehlenden Prozessen eine Annahme |
| Vorschriften | Wortlaut mit Fassung, dazu Entscheidungen und Aufsichtspositionen |
| Würdigung | Je Frage: Voraussetzung, Auslegung, Anwendung auf den Ablauf, Zwischenergebnis |
| Gegenargumente | Was gegen das Ergebnis spricht und wie sicher es ist |
| Ergebnis je Vorgang | Stufe und Vorschrift für jeden einzelnen Vorgang |
| Mindestbeitrag | Auslöser, zuständige Person, nötige Angaben und Befugnisse, Frist, Nachweis |
| Eigene Regeln | Kontrollen der App, die kein Gesetz verlangt, etwa das Vier-Augen-Prinzip |
| Umsetzung | Was sich am Prozess ändern müsste, mit Voraussetzungen |
| Offene Punkte | Fehlende Quellen und Fragen für eine juristische Prüfung |

### Stufen

| Stufe | Bedeutung |
| --- | --- |
| 0 Kein Mensch | Eine Regel erledigt jeden Fall |
| 1 Auf Verlangen | Eine Regel entscheidet, der Kunde kann eine Person einschalten |
| 2 In bestimmten Fällen | Das Gesetz verlangt nur für beschriebene Fälle eine Person |
| 3 In jedem Fall | Jede Entscheidung braucht eine Person |
| 4 Bestimmte Funktion | Nur Geschäftsleitung, Schlüsselfunktion oder eine zugelassene Person, etwa ein Anwalt |
| Ungeklärt | Quellen reichen nicht oder widersprechen sich. Der heutige Ablauf bleibt |

Die laufende Überwachung automatischer Abläufe (G2) gilt für alle Stufen und wird getrennt ausgewiesen. Stufe 0 heißt also nicht, dass niemand verantwortlich ist.

### Regeln für die Bewertung

- Jede Einstufung über 0 nennt die Vorschrift, die den Menschen verlangt. Eine Gewohnheit reicht nicht.
- Stufe 0 nennt die geprüften Vorschriften und die Grenze der Prüfung.
- Zitate müssen wörtlich in der gespeicherten Quelle stehen. Fehlt die Quelle, ist der Punkt ungeklärt.
- Der kleinste zulässige Beitrag darf kein bloßes Abnicken sein, sonst gilt die Entscheidung rechtlich weiter als automatisch.
- Keine Kundendaten in Gutachten.

## Ergebnisse aus Schritt 41

| Gutachten | Ergebnis | Sicherheit |
| --- | --- | --- |
| G1 Automatisierte Entscheidungen | Belastende Entscheidungen mit rechtlicher Wirkung brauchen eine Person. Volle Leistungen aus dem Versicherungsvertrag darf eine Regel zusagen (§ 37 Abs. 1 Nr. 1 BDSG). Eine Prüfung erst nach Anfechtung ersetzt diese Erlaubnis nicht. Automatische Ablehnungen im Schadenfall sind am ehesten vertretbar, wenn der Kunde die Sofortentscheidung ausdrücklich und freiwillig wählt und danach eine Person verlangen kann. Seine Einwilligung gilt nicht für den Geschädigten, und bei Kindern sollte eine Person entscheiden | Vertretbar |
| G2 Verantwortung und Kontrolle | Das Aufsichtsrecht verlangt keinen Menschen je Fall, aber benannte Verantwortliche, Eingriffsmöglichkeit, Tests und Stichproben. Zwei Personen sind nur bei wesentlichen Unternehmensentscheidungen vorgeschrieben. Daneben gilt G1, die strengere Anforderung geht vor | Gut belegt |
| G3 Einsatz von KI | In der Schaden- und Haftpflichtversicherung keine zusätzliche Pflicht zu einer Person je Fall, solange KI nicht die Bonität bewertet. Die EIOPA erwartet trotzdem Kontrollen, Erklärbarkeit und Beschwerdewege je nach Risiko | Vertretbar |
| B12 Rechnung, Zahlung, Guthaben | Alle sieben Vorgänge: kein Mensch | Gut belegt |
| B10 Kündigung wegen Zahlungsverzugs | Kündigung: in jedem Fall. Vorschlag, Verzicht und Wiederaufleben: kein Mensch | Vertretbar |
| B17 Schadenentscheidung | In bestimmten Fällen: Ablehnung, Kürzung und Teilleistung ohne wirksame Einwilligung, Gesundheitsdaten | Vertretbar |

Dabei aufgefallene Abweichungen vom Gesetz, alle seit dem 27.12.2026 behoben:

- Der erste Beitrag wurde wie ein Folgebeitrag gekündigt. Jetzt ist nur der [Rücktritt nach § 37 VVG](../vertrag/versichererkuendigung.md#rücktritt-beim-ersten-beitrag) möglich (B10).
- Zahlungen ohne Zuordnung glichen die älteste Forderung aus. Jetzt gilt die [Reihenfolge des § 366 Abs. 2 BGB](../zahlung/zahlungen.md#verrechnung) (B12).
- Dauert die Prüfung eines Schadens länger als einen Monat, kann der Kunde jetzt einen [Abschlag nach § 14 Abs. 2 VVG](../schaden/schadenentscheidung.md#abschlag-bei-langer-prüfung) verlangen (B17).

### Abgleich der Gutachten

Am 27. Dezember 2026 wurden alle sechs Gutachten gegeneinander und gegen den Stand der App geprüft. Keine Stufe hat sich geändert.

| Auffällig | Gelöst durch |
| --- | --- |
| G2 nannte automatische Schadenentscheidungen zulässig, ohne Art. 22 DSGVO zu erwähnen | Vorbehalt in der Kurzantwort und eigener Abschnitt in G2, Verweis in G1 |
| G1 hält eine automatische Ablehnung mit Einwilligung für vertretbar, B17 und G3 schlossen sie aus | B17 und G3 nennen Einwilligung und Grenzen |
| G3 vermisste eine Position der EIOPA, sie lag aber in der Rechtsdatenbank | Abschnitt zur Stellungnahme vom August 2025 |
| Laut G3 verliert der Kunde durch Fehler der KI nichts, B17 nennt das Kündigungsrecht nach einem Anerkenntnis | G3 berichtigt |
| G1 verlangte die Folgenabschätzung erst vor der ersten belastenden automatischen Entscheidung | Gilt auch für Vorschläge und laufende Abläufe |
| B10, B17 und G1 beschrieben Umgesetztes als offen | An Fallaufbereitung und Einwilligung angepasst |

Neu behandelt sind Geschädigte, Kinder, Benachteiligung durch KI sowie Anträge und Mahnungen, die heute automatisch laufen. Als offen vermerkt sind die geplante Änderung des Art. 22 DSGVO (Verfahren 2025/0360, noch nicht beschlossen) und die Mitbestimmung bei Auswertungen über Beschäftigte.

Beim Schreiben der übrigen 54 Gutachten wurden alle 60 noch einmal verglichen: Jeder Verweis führt zu einem Gutachten, das die Frage behandelt. Aussagen über die App stützen sich auf den Vorgangskatalog und Stichproben im Code. Mehrere Entwürfe wurden dabei berichtigt.

**Bei Änderungen an Gutachten** immer beide Ebenen prüfen: Aufsichtsrecht für den Ablauf (G2) und Datenschutzrecht für den Einzelfall (G1). Wird Art. 22 DSGVO geändert, sind G1, B10 und B17 neu zu bewerten.

## Ergebnisse aus Schritt 42

Alle 342 Vorgänge sind eingestuft (Stand Schritt 81): **220 brauchen keinen Menschen**, 5 nur auf Verlangen, 59 in bestimmten Fällen, 36 in jedem Fall, 21 eine bestimmte Funktion, einer ist ungeklärt. Das ist die Rechtslage nach Ansicht der Gutachten und nicht der heutige Ablauf.

| Stufe | Vorgänge |
| --- | --- |
| Bestimmte Funktion | Beitragsanpassung freigeben (B7), Auslegungen und Einordnungen freigeben (B30), Prüfbefunde und Gutachten freigeben (B31), Bericht an die Aufsicht genehmigen (B32), Zuständige für automatische Abläufe benennen, Abläufe fortsetzen und neue Regeln freigeben (B33), Abweichungen zwischen Bank und Buchung erklären (B12), über Beschlüsse abstimmen (B35), Zugang zu Gesundheitsakten erlauben und Rückstellungen für Renten bestätigen (B42), Sachverständige zulassen (B43), Tatsachen der Betrugsregel abschalten (B16) |
| In jedem Fall | Kündigung und Rücktritt wegen Zahlungsverzugs (B10), ordentliche Kündigung, auch statt einer Verlängerung (B8), und Kündigung nach Schaden (B11), Klage oder Mahnbescheid freigeben (B14), Klagen gegen Kunden abwehren (B19), Stichproben prüfen (B33), mögliche Sanktionstreffer klären (B34), Vorfälle einstufen und melden, Kunden unterrichten oder darauf verzichten (B36), Dienstleister einstufen (B37), Datenschutz-Nachweise und Rat (B38), Unterlagen und Stellungnahme zu einem Tarif, Verkaufsstopp (B39), falsche Angaben und Gefahrerhöhung bewerten, Folgen wählen und Schreiben unterschreiben (B40), Gesundheitsakten führen, Renten festsetzen, freigeben und prüfen (B42), Rückgriff von Hand fordern (B44) |
| In bestimmten Fällen | Unklare Identität und Dubletten (B2), Entscheidung über eine Übertragung (B5), Geburtsdatum mit Folgen für den Vertrag (B4), Todesfall samt Zurückweisen einer Online-Meldung (B6), Mahnsperre vorzeitig aufheben (B13), bestätigte Sanktionstreffer melden (B34), Wechsel in Schlüsselfunktionen anzeigen (B35), Vorfälle abschließen (B36), unklare oder verneinte Deckung (B15, B16), Ablehnung, Kürzung und Abschlag (B17), Zahlung verweigern (B18), Einspruch zurückweisen (B20), Vergleich, Rechtsmittel und Fristen (B21), unklare Nachrichten (B22), Datenschutzantrag ablehnen (B23), besondere Rechte vergeben und einen zweiten Faktor zurücksetzen (B26), Tests mit Kunden abwägen (B27), Zugang zu KI-Modellen sperren und Budget festlegen (B33), Gutachten beauftragen und würdigen (B43), Rückgriff beenden, Antworten bewerten und verzichten (B44) |
| Auf Verlangen | Antrag ablehnen (B1), Antrag ohne Identitätsnachweis beenden (B2), Widerruf ablehnen (B3), Wechsel des Versicherungsnehmers und Antwort der neuen Person bei der Übertragung (B5) |
| Ungeklärt | Fremde Website zum Abruf freigeben (B28), weil Urheberrecht und Schutz von Datenbanken in der Rechtsdatenbank fehlen |

### Rangliste der möglichen Automatisierungen

Verglichen wurde je Aufgabe der heutige Ablauf mit der Einstufung. Die Reihenfolge richtet sich zuerst nach der Rechtssicherheit, dann nach dem Nutzen für Kunden und zuletzt nach den Voraussetzungen. **Häufigkeiten sind nicht gemessen**, weil es keinen echten Betrieb gibt. Schritte, Abnahme und Entscheidungen stehen im [Umbauplan](../plaene/automatisierungsumbau.md), freigegeben am 28. Dezember 2026. Umgesetzt sind Rang 1, 5 und 6 mit [Schritt 49 Teil 1](../kunden/kundenportal-daten.md), Rang 2 mit [Schritt 49 Teil 2](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal) und Rang 4 mit [Schritt 50](../betrieb/folgearbeiten.md).

| Rang | Automatisierung | Gutachten | Was beim Menschen bleibt | Vorher nötig |
| ---: | --- | --- | --- | --- |
| 1 | Datenauskunft im Portal selbst abrufen, Löschung und Einschränkung dort beantragen | B23 | Ablehnung, zweifelhafte Identität, Abwägungen | – |
| 2 | Vertrag im Portal auf eine andere Person übertragen, mit Zustimmung beider Kunden | B5 | Prüfung auf Verlangen nach einer Ablehnung | Regel für offene Beiträge und Guthaben |
| 3 | Zahlungsvorschlag mit der Schadenentscheidung von selbst erzeugen | B18 | Freigabe wie heute (E8) | – |
| 4 | Fehlende Dokumente nachholen und Prüfliste schließen, Versand nach fester Regel wiederholen | B24, B22 | Fälle, die sich nicht lösen lassen | – |
| 5 | Geburtsdatum im Portal berichtigen | B4 | Fälle, in denen der Vertrag nicht zustande gekommen wäre | – |
| 6 | Dubletten vom Kunden mit einem Code bestätigen lassen | B2 | Fälle ohne eindeutigen Nachweis | – |
| 7 | Zahlungen aus Kontoauszügen buchen, Guthaben auszahlen, Rückzahlungen erkennen | B12, B18 | Nach Gesetz nichts, sinnvoll bei unklarer Zuordnung | Umgesetzt mit [Schritt 51](../zahlung/zahlungsverkehr.md) für erfundene Auszüge, offen ist die Anbindung einer Bank |
| 8 | Löschlauf nach festem Plan ohne Freigabe | B23 | Abbruch bei ungewöhnlichen Mengen | Entscheidung über eigene Kontrolle |
| 9 | Mahnsperre bei Stundung und Einspruch von selbst setzen und beenden | B13 | Vorzeitiges Aufheben | Regeln für Stundungen |
| 10 | Eindeutige Schäden ohne Person prüfen und voll zusagen | B16, B17 | Jede Ablehnung und Kürzung, Personenschäden, unklare Fälle | Umgesetzt mit [Schritt 52](../schaden/kleine-schaeden.md), offen sind die Prüfung der [Folgenabschätzung](folgenabschaetzung-kleine-schaeden.md) und die Freigabe |
| 11 | Zusagen aus Rang 10 ohne zweite Person auszahlen | B18 | Beträge über der Grenze, neue Bankverbindung | Umgesetzt mit [Schritt 52](../schaden/kleine-schaeden.md) bis 500 € (E37, E38) |
| 12 | Eindeutige Einsprüche zugunsten des Kunden sofort erledigen | B20 | Bewertung und Zurückweisung | Liste eindeutiger Fälle |
| 13 | Klagevorschläge nach festen Merkmalen erstellen | B14 | Freigabe durch eine Person | – |
| 14 | Nachrichten einordnen und einfache Fragen beantworten | B22, N3 | Unklare Anliegen, versteckte Kündigungen und Einsprüche | KI-Modell, Kennzeichnung, Messung |
| 15 | Gleichartige Tests innerhalb einer freigegebenen Art starten | B27 | Einmalige Abwägung je Art | Umgesetzt mit [Schritt 54](../betrieb/experimente.md#testarten-schritt-54-e42) |
| 16 | Konten aus Personaldaten anlegen und sperren | B26 | Besondere Rechte | Umgesetzt mit [Schritt 54](../betrieb/konten-personaldatei.md), Datei wird von Hand eingelesen |
| 17 | Erkannte Tarife ohne Bestätigung übernehmen | B28 | Freigabe der Quelle | Umgesetzt mit [Schritt 54](../vertrag/tarifvorschlaege.md#übernahme-ohne-bestätigung-schritt-54-e43), greift ab 200 geprüften Vorschlägen |

Nicht auf der Liste stehen Kündigungen durch den Versicherer, Klagen, Todesfall, Beitragsanpassung und rechtliche Freigaben. Dort lässt sich nur die Vorbereitung weiter verbessern.

### Mögliche Abweichungen in der App

Beim Schreiben aufgefallen, noch nicht geändert. Den fehlenden zweiten Faktor im Portal (B25, N20) hat [Schritt 49](../kunden/kundenportal-daten.md) behoben, vier weitere [Schritt 46](../plaene/automatisierungsumbau.md#46-abweichungen-vom-gesetz-beheben): Verlängerung um mehr als ein Jahr, Nichtverlängerung allein durch eine Regel, der Wortlaut der Schadenmeldung und der fehlende Nachweis der letzten Mahnung.

| Befund | Vorschrift | Gutachten |
| --- | --- | --- |
| Beitragsanpassungen gibt irgendeine zweite Person frei und nicht die Geschäftsleitung. Diese Rolle fehlt in der App | § 23 VAG | B7, N18 |

## Ergebnisse aus Schritt 43

Die 25 Gutachten zu fehlenden Prozessen stufen 108 Schritte ein: 49 ohne Menschen, 1 auf Verlangen, 16 in bestimmten Fällen, 20 in jedem Fall, 21 mit bestimmter Funktion, 1 ungeklärt. Unternehmensführung braucht also deutlich mehr Menschen als die Bearbeitung von Verträgen.

| Nr. | Ohne Menschen möglich | Mensch vorgeschrieben |
| --- | --- | --- |
| N1 Produktfreigabe | Unterlagen, Kennzahlen, gesetzliche Mindestwerte | Freigabe durch die Leitung |
| N2 Tarifkalkulation | Auswertung, Vorschlag, Anwendung des Tarifs | Beschluss der Leitung, Stellungnahme der Versicherungsmathematik |
| N3 Beratung und Chatbot | Erklären, Unterlagen, Dokumentation, Antworten mit Kennzeichnung | Unklarer Bedarf und auf Wunsch |
| N4 Vermittler | Registerabgleich, Provision | Vergütungsmodell, Beschwerden, zweifelhafte Zuverlässigkeit |
| N5 Falsche Angaben | Hinweise erkennen, Fristen, Meldungen aufnehmen | Rücktritt, Kündigung, Anfechtung. Schriftform mit Unterschrift nötig |
| N6 Wegfall des Risikos | Abwicklung auf Meldung des Kunden, Ausgleich zwischen Versicherern | Wegfall ohne Meldung annehmen |
| N7 Rückgriff | Erkennen, berechnen, Forderung an Unternehmen | Forderung an Privatpersonen, Vergleich, Klage |
| N8 Dienstleister im Schaden | Auswahl aus geprüftem Kreis, Rechnungen | Aufnahme in den Kreis, Gutachten zum Nachteil des Kunden |
| N9 Personenschäden | Unterlagen anfordern, Rente auszahlen | Haftung und Entschädigung, Verantwortlicher Aktuar für Renten |
| N10 Betrugserkennung | Hinweise, Fall an eine Person geben | Verdacht bewerten, ablehnen, anzeigen |
| N11 Sanktionen | Listenabgleich, sofortige Sperre | Treffer am selben Tag klären |
| N12 Reserven | Bilden, berechnen, Datenprüfung | Methoden durch Versicherungsmathematik, ungewöhnliche Schäden |
| N13 Rückversicherung | Zuordnen, melden, abrechnen, überwachen | Kauf und Verlängerung |
| N14 Kapitalanlage | Geldbedarf, Überwachung | Anlagepolitik, ungewöhnliche Anlagen |
| N15 Buchhaltung | Buchen, abstimmen, veröffentlichen | Abschluss aufstellen, unterschreiben, prüfen |
| N16 Versicherungsteuer | Berechnen, anmelden, bezahlen | Fehler und neue Steuersätze |
| N17 Solvabilität | Berechnen, überwachen, Meldungen vorbereiten | Risikobeurteilung durch den gesamten Vorstand, Genehmigungen |
| N18 Leitung | Berichte, Überwachung | Zwei leitende Personen, je eine Person für vier Schlüsselfunktionen |
| N19 Ausgliederung | Leistung messen | Wichtige Verträge genehmigen, Schlüsselfunktionen beurteilen |
| N20 IT und Notfälle | Überwachen, sichern, sperren | Vorfälle melden, Pläne beschließen, unabhängig testen |
| N21 Datenpannen | Erkennen, Entwurf, Verzeichnis | Risiko bewerten, Folgenabschätzung, Datenschutzbeauftragte |
| N22 KI einführen | Tests, Überwachung, Abschaltung | Freigabe, unabhängige Bewertung |
| N23 Hinweise von Beschäftigten | Eingang, Fristen, Löschung | Bearbeitung durch beauftragte Personen |
| N24 Werbung | Einwilligungen, Versand | Neue Inhalte freigeben |
| N25 Aufbewahrung | Fristen, Vernichtung | Plan festlegen, Ausnahmen |

### Reihenfolge für eine spätere Umsetzung

Die Anforderungen stehen je Gutachten im Abschnitt „Umsetzung“. Empfohlene Reihenfolge:

1. **Vor jeder echten Zahlung:** Sanktionsprüfung (N11, B34). Der Ablauf steht seit [Schritt 51](../zahlung/zahlungsverkehr.md#sanktionsprüfung), es fehlt der tägliche Abruf der echten Liste.
2. **Vor echten Kunden:** Leitung und Schlüsselfunktionen als Rollen (N18), Produktfreigabe (N1), Tarif mit belegten Faktoren (N2), Sicherheit und Notfälle (N20), Datenpannen (N21). Rollen und Beschlüsse (B35), Vorfälle und Datenpannen (B36) sowie IT-Betrieb (B37) sowie Datenschutz-Nachweise (B38) und Produktfreigabe (B39) stehen, die übrigen Teile regelt der [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md).
3. **Vor KI oder automatischen Zusagen:** Einführung und Überwachung von KI (N22), Betrugshinweise (N10, drei Tatsachen seit [Schritt 52](../schaden/kleine-schaeden.md), für alle Schäden und mit Messung seit [Schritt 81](../schaden/rueckgriff.md)), Beratung (N3).
4. **Für den laufenden Versicherungsbetrieb:** falsche Angaben (N5, umgesetzt, siehe B40), Personenschäden (N9, umgesetzt, siehe B42), Reserven (N12), Rückgriff (N7, umgesetzt, siehe B44), Dienstleister (N8, umgesetzt für Sachverständige, siehe B43, und N19), Aufbewahrung (N25).
5. **Unternehmensprozesse, je nach Zweck der Demo:** N4, N6 (umgesetzt, siehe B41), N13 bis N17, N23, N24.

Für den Betrieb eines echten Versicherers wären die Punkte 1 bis 3 und die Pflichten aus N13 bis N17 und N23 zwingend. Als kleinste Besetzung nennt das Gesetz mindestens zwei leitende Personen, Verantwortliche für vier Schlüsselfunktionen, eine Meldestelle und einen Abschlussprüfer. Manche Aufgaben lassen sich verbinden oder auslagern.

## Speicherung

| Ort | Inhalt |
| --- | --- |
| `backend/processes/opinions/` | Ausgangstext je Gutachten im Repository, damit er versioniert und gesichert ist |
| `data/legal.db` | Unveränderliche Fassungen mit Belegen, Verfasser, Stand, Freigabe und Ablehnung |

Der Server übernimmt neue Fassungen beim Start und nach jedem Abruf der Rechtsquellen als Vorschlag, dieselbe Fassung nur einmal. Er prüft dabei jedes Zitat gegen die Rechtsdatenbank. Fehlt die Quelle, wird die Fassung nicht übernommen, und die Webapp nennt den Grund. Freigeben und ablehnen kann nur die Rolle `legal`, einzeln je Gutachten.

Ändern sich Vorgang, Vorschrift oder Rechtsprechung, gilt ein Gutachten als **erneut zu prüfen**. Dafür gelten die Regeln der [Prüfaufträge](rechtsdatenbank.md#prüfaufträge).

Belege aus Entscheidungen und Aufsichtspositionen speichern Fundstelle und Prüfsumme statt des Wortlauts. Zieht das Gericht eine Entscheidung zurück, verschwindet der Wortlaut also auch hier.

### Datei je Gutachten

`backend/processes/opinions/texts/<kennung>.toml`, etwa `b12.toml`. Alle Angaben sind Pflicht, einzelne dürfen leer sein:

| Angabe | Inhalt |
| --- | --- |
| `written_on`, `model` | Rechtsstand und Modell, das den Text geschrieben hat |
| `subject` | Prüfsumme der Vorgänge. Ändern sich Voraussetzungen, Folgen oder Zustände, passt sie nicht mehr |
| `certainty` | `high`, `medium` oder `low` |
| `builds_on` | Grundlagen wie `["G1"]`. Solange eine davon nicht freigegeben ist, steht das Gutachten unter Vorbehalt |
| `question`, `short_answer`, `facts`, `counter` | Frage, Kurzantwort, Sachverhalt, Gegenargumente |
| `minimum`, `own_rules`, `changes`, `open_points` | Mindestbeitrag (Pflicht ab Stufe 1), eigene Regeln, Umsetzung, offene Punkte (Pflicht bei „Ungeklärt“) |
| `[[sections]]` | Würdigung: `title`, `text`, `result`. Texte ohne Auszeichnung wie Fettschrift, jede Zeile wird ein Absatz |
| `[[ratings]]` | `event` oder bei fehlenden Prozessen `title`, dazu `level` (`0` bis `4`, `open`), `reason`, `provisions` wie `§ 38 VVG; Art. 22 DSGVO` |
| `[[sources]]` | `kind` (`provision` mit `act` und `key`, `decision` oder `position` mit `id` und `place`), `quote`, `direction` (`supports`, `limits`, `contradicts`) |

Im Text steht jeder Beleg mit seiner Nummer, etwa `[1]`. Prüfen, ohne zu speichern:

```bash
python3 -m backend.jobs.legal_opinions --check B12
```

Ohne `--check` übernimmt der Befehl die Texte.

### Neue Gesetze

HGB (§§ 238 bis 342), AO, AktG (Vorstand und Aufsichtsrat), GwG, AWG, UWG, AGG, HinSchG, BFSG, GewO (Auszug mit § 34d), Erbrecht im BGB sowie die EU-Verordnungen 2580/2001 und 269/2014 zu Finanzsanktionen. **Die Anhänge der beiden Verordnungen werden nicht gespeichert**, weil sie Namen von Personen enthalten. Ein echter Sanktionsabgleich braucht eine eigene, aktuelle Quelle.

Beim Probeabruf am 27. Dezember 2026 in einen Testbestand kamen alle zwölf neuen Rechtsakte und der erweiterte Auszug des BGB vollständig an. In den eigenen Bestand holt sie die Rolle `legal` unter „Aktualisierung“ oder der tägliche Lauf.

## Webapp

| Ort | Anzeige |
| --- | --- |
| Interne Steuerung → Rechtsdatenbank → **Gutachten** (`/intern#/legal/gutachten`) | Übersicht mit Stufen je Bereich als Diagramm, Filter nach Bereich, Stufe, Stand und vorhanden oder fehlend, Suche. Einzelansicht mit allen Abschnitten, Belegen, früheren Fassungen und Freigabe |
| Technik → Mitarbeiterbeteiligung | Je Aufgabe Stufe, Stand und Link für jeden Vorgang. Sind alle freigegeben eingestuft, geht das der bisherigen Kurzeinschätzung vor |
| Technik → Vorgangskatalog | Stufe, Stand und Link je Vorgang |

Volltexte brauchen die Rolle `internal`. Die Rolle `technical` sieht Stufe und Kurzantwort.

## Vorgehen

| Schritt | Inhalt | Ergebnis | Modell und Aufwand |
| --- | --- | --- | --- |
| 40 (umgesetzt) | Speicherung, Webapp und fehlende Gesetze ins Register aufnehmen (HGB, AO, GwG, UWG, HinSchG, Erbrecht im BGB, Sanktionsrecht) | Leere, geprüfte Technik. Danach startet die Rolle `legal` den Abruf in der Webapp | erledigt |
| 41 (umgesetzt) | G1 bis G3 und drei Muster: B12 Zahlungen, B10 Kündigung wegen Zahlungsverzugs, B17 Schadenentscheidung | Du prüfst Form und Tiefe, bevor die übrigen folgen | erledigt |
| 42 (umgesetzt) | Übrige 29 Gutachten zu vorhandenen Prozessen | Jeder Vorgang ist eingestuft, dazu die [Rangliste](#rangliste-der-möglichen-automatisierungen) | erledigt |
| 43 (umgesetzt) | 25 Gutachten zu fehlenden Prozessen | [Anforderungen](#ergebnisse-aus-schritt-43) für spätere Umsetzung | erledigt |

Automatisierungen selbst sind nicht Teil dieses Vorhabens. Sie werden danach einzeln geplant und freigegeben.

## Abnahme

1. Jeder Vorgang des Katalogs gehört zu genau einem Gutachten. Ein neuer Vorgang ohne Gutachten lässt einen Test fehlschlagen.
2. Jeder Vorgang hat eine Stufe. Ab Stufe 1 sind Vorschrift und Mindestbeitrag Pflicht.
3. Ein falsches Zitat verhindert die Übernahme. Gespeicherte Fassungen lassen sich nicht ändern.
4. Ohne Rolle `legal` ist keine Freigabe möglich. Ein ungeprüftes Gutachten ist überall als solches erkennbar.
5. Eine geänderte Vorschrift oder ein geänderter Vorgang setzt das Gutachten auf „erneut zu prüfen“.
6. Vom Vorgang zum Gutachten und zurück führt je ein Link.
7. Kein Gutachten ändert von sich aus einen Ablauf.

Die Technik erfüllt die Punkte 1 und 3 bis 7, geprüft in `tests/test_gutachten.py`, `tests/test_vorgangspfade_allgemein.py` und `tests/legal-opinions.test.mjs`. Punkt 2 prüft jeder Text bei der Übernahme. Seit Schritt 42 sind alle Vorgänge eingestuft, derzeit 225.

**Menschliche Beteiligung:** Die Übernahme läuft ohne Menschen. Für die Freigabe verlangt kein Gesetz eine Person. Sie bleibt, weil ein KI-Text sonst ungeprüft Grundlage für neue Automatisierungen würde (E33).

## Entscheidungen

Mit dem Plan am 27. Dezember 2026 wie vorgeschlagen freigegeben.

| Nr. | Frage | Entscheidung |
| --- | --- | --- |
| E30 | Zuschnitt der Gutachten | 60 Gutachten wie oben, jeder Vorgang einzeln eingestuft |
| E31 | Umfang der fehlenden Prozesse | Privathaftpflicht und Unternehmensprozesse, ohne Leben, Kranken und Kfz |
| E32 | Eigene Kontrollen ohne gesetzlichen Zwang, etwa zwei Personen bei Schadenzahlungen (E8) oder die Bestätigung von Tarifvorschlägen (E28) | Gutachten nennen sie nur. Über die Abschaffung entscheidest du danach einzeln |
| E33 | Prüfung durch Menschen | Freigabe durch die Rolle `legal`. Vor einem echten Betrieb zusätzlich eine juristische Prüfung |

## Grenzen

- Kommentare und Verlagsdatenbanken fehlen, ebenso die meisten Gerichte außerhalb Nordrhein-Westfalens. Herrschende Meinungen lassen sich deshalb nur eingeschränkt belegen.
- Fehlende Prozesse werden an einem angenommenen Ablauf beurteilt. Mit dem echten Entwurf ist das Gutachten zu erneuern.
- Rechtsstand ist der Tag des letzten Abrufs.
