# Geburtsdatum und Datenschutz

## Geburtsdatum

- Neue Anträge und Beitragsberechnungen verlangen ein Geburtsdatum. Das Alter wird daraus zum Wirksamkeitsdatum berechnet (`backend/modules/products/age.py`). Ein mitgeschicktes Alter wird ersetzt.
- Ein Antrag verwendet das Alter zum Versicherungsbeginn, eine Neuberechnung das Alter zum Wirksamkeitsdatum der Änderung. Ein Geburtstag allein löst keine Neuberechnung aus.
- Anonyme Berechnungen (`calculations.db`) speichern nur das Alter, nicht das Geburtsdatum.
- Altbestände behalten das damals erfasste Alter.
- Das Geburtsdatum gehört zur Kundenversion und wird beim Identitätsabgleich verwendet, siehe [Kundenidentität](../kunden/kundenidentitaet.md). Es steht außerdem in `application_calculations`, `policy_premium_calculations`, `identity_requests`, `policy_changes`, in Vertragsständen und in Nachträgen.

## Auskunft und Löschung

Fristen, Umfang und Ablauf stehen unter [Auskunft, Sperrung und Löschung](auskunft-loeschung.md). Eine Berichtigung erfolgt als neue Kundenversion, beim Geburtsdatum mit Neuberechnung der Verträge.
