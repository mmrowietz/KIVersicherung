# Flache Tarifparameter und Kundenmerkmale

## Abnahme

- Kundenmerkmale sind einzeln abfragbare Spalten.
- Jede Antragsberechnung speichert Tarifinputs, Produktversion, Betrag und Zeitpunkt in eigenen Spalten.
- Die Antragsberechnung ist mit dem Antrag verknüpft. Frühere Berechnungen bleiben erhalten.
- Bestehende Antragsdaten werden ohne Verlust ihrer Werte migriert.
- Strukturierte Leistungsinhalte und historische Ereignis-Snapshots bleiben lesbar.

## Speicherung

`customers` enthält Namen, Anschrift und E-Mail in einzelnen Spalten. Für den eindeutigen Vergleich existieren zusätzlich normalisierte Spalten und ein zusammengesetzter eindeutiger Index. Der bisherige technische `identity_key` enthält nach der Migration nur noch die Kunden-ID.

`application_calculations` enthält je Berechnung eine Zeile mit Antrag, Produkt, Version, Postleitzahl, Alter, Familienstand, Kinderzahl, Beitragsbestandteilen, Beitrag, Währung und Zeitraum. Zeitgrenzen sind ebenfalls eigene Spalten. Die Policenversion verweist auf die verwendete Berechnungs-ID. Eine spätere Berechnung verändert diese Referenz nicht.

Variable Leistungsinhalte bleiben als JSON erhalten. Bereits gespeicherte historische Ereignis-Snapshots bleiben unverändert. Neue Snapshots referenzieren die Berechnung. Die API stellt Eingaben und Ergebnis weiterhin als bequemes Antwortobjekt bereit.

Beim Start werden ältere Antragszeilen in `application_calculations` übernommen. Nach erfolgreicher Übernahme werden die alten JSON-Spalten `inputs` und `quote` entfernt. Für das Entfernen wird SQLite ab Version 3.35 benötigt.

Unter **Neuanträge → Berechnungen anzeigen** sind die gespeicherten Berechnungen abrufbar. Die API liefert sie unter `GET /api/internal/applications/{id}/calculations`.
