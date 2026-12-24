# Geburtsdatum, Datenschutz und Löschkonzept

## Geburtsdatum

- Neue Anträge und Beitragsberechnungen verlangen ein Geburtsdatum. Das Alter wird daraus zum Wirksamkeitsdatum berechnet (`backend/modules/products/age.py`). Ein mitgeschicktes Alter wird ersetzt.
- Ein Antrag verwendet das Alter zum Versicherungsbeginn, eine Neuberechnung das Alter zum Wirksamkeitsdatum der Änderung. Ein Geburtstag allein löst keine Neuberechnung aus.
- Anonyme Berechnungen (`calculations.db`) speichern nur das Alter, nicht das Geburtsdatum.
- Altbestände behalten das damals erfasste Alter.
- Das Geburtsdatum gehört zur Kundenversion und wird beim Identitätsabgleich verwendet, siehe [Kundenidentität](kundenidentitaet.md). Es steht außerdem in `application_calculations`, `policy_premium_calculations`, `identity_requests`, `policy_changes`, in Vertragsständen und in Nachträgen.

## Löschkonzept (Entwurf, noch nicht umgesetzt)

Die Fristen sind Arbeitsannahmen. Sie müssen vor einem Betrieb mit echten Daten rechtlich geprüft und beschlossen werden.

| Datenklasse | Tabellen | Auslöser | Vorgeschlagene Frist | Maßnahme |
| --- | --- | --- | --- | --- |
| Anonyme Berechnungen | `premium_calculations` | Berechnung | 90 Tage | Löschen |
| Abgelehnte oder widerrufene Anträge ohne Vertrag | `applications` und abhängige | Entscheidung | 3 Jahre zum Jahresende | Personenbezug entfernen |
| Verträge, Änderungen, Fristprüfungen | `issued_policies`, `policy_*` | Vertragsende | 10 Jahre zum Jahresende | Personenbezug entfernen |
| Rechnungen und Policendokumente | `invoices`, `documents` | Ausstellung | 10 Jahre zum Jahresende | Löschen |
| Zahlungsjournal | `payments` | Buchung | 10 Jahre zum Jahresende | Verwendungszweck und Begründung überschreiben |
| Versicherungsnehmerwechsel | `policy_holder_requests`, `policy_changes` | Vertragsende | 10 Jahre zum Jahresende | Begründung und Merkmale überschreiben, je Kunde getrennt |
| Todesfallmeldungen | `customer_death_*`, `policy_change_withdrawals` | Vertragsende, bei Rücknahme deren Datum | 10 Jahre zum Jahresende | Ansprechpartner, Angabe zur Meldung und Begründung überschreiben. Der Ansprechpartner ist kein Kunde und bei Auskunft und Löschung getrennt zu behandeln, auch in `documents` der Art `death` |
| Lastschriftmandate | `sepa_mandates`, `sepa_mandate_endings` | Ende des Mandats, spätestens Vertragsende | 10 Jahre zum Jahresende | Kontoinhaber, IBAN und Begründung überschreiben |
| Mahnverfahren, Mahnsperren und Kündigungsvorschläge | `dunning_*`, `termination_proposal*` | Ende des Verfahrens | 10 Jahre zum Jahresende | Begründung überschreiben |
| Kundenmerkmale und Identitätsprüfung | `customers`, `customer_versions`, `identity_*` | letzter abhängiger Datensatz abgelaufen | keine eigene Frist | Anonymisieren |
| Sitzungen und Anmeldeversuche | `sessions`, `login_attempts` | Ablauf | 30 Tage | Löschen |

### Umgang mit der Historie

Die bitemporale Historie bleibt in ihrer Struktur erhalten. Nach Fristablauf werden personenbezogene Spalten und JSON-Felder überschrieben (Name, Anschrift, E-Mail, Geburtsdatum, Freitextbegründungen). Kennungen, Zeitintervalle, Beträge und Entscheidungsergebnisse bleiben. Jeder Lauf wird mit Zeitpunkt, Regelversion und Anzahl protokolliert, ohne die gelöschten Werte.

Dabei sind auch Kopien zu erfassen: `policy_snapshots`, `domain_events`, `identity_requests` und die Sicherungen unter `data/backups/`.

### Auskunft, Berichtigung, Löschersuchen

- Berichtigung erfolgt als neue Kundenversion. Für das Geburtsdatum gibt es einen eigenen Vorgang mit Neuberechnung der Verträge.
- Für Auskunft und Löschersuchen fehlt noch ein Ablauf. Ein Ersuchen innerhalb laufender Aufbewahrungsfristen führt zur Einschränkung der Verarbeitung statt zur Löschung.

## Vor der Umsetzung zu entscheiden

1. Gelten die vorgeschlagenen Fristen?
2. Wer gibt Löschläufe frei, und wie werden Sperren (etwa bei offenen Streitfällen) erfasst?
3. Wie lange werden Sicherungen aufbewahrt?
