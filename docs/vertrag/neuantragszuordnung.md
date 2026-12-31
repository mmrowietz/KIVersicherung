# Kundenzuordnung im Neuantrag

## Abnahme

- Neuanträge enthalten keine Begründung und keine vom Kunden vorgegebene Kunden-ID oder Policenreferenz.
- Das System vergibt bei einem neuen Kunden eine ID und ordnet einen eindeutigen aktuellen Volltreffer einem bestehenden Kunden zu.
- Mehrdeutige oder historische Treffer sowie Treffer mit abweichendem Geburtsdatum gehen zur internen Prüfung. Die Entscheidung wird mit einem systemseitigen Grund historisiert.
- Die Vertragsgrenze wird nach der Zuordnung geprüft. Eine Prüfung darf keinen zusätzlichen Kunden mit identischen Merkmalen erzeugen.
- Die Webapp trennt Antragseingabe und interne Identitätsprüfung. Die interne Prüfung ist seit dem [automatischen Abschluss](automatischer-abschluss.md) die Ausnahme und benötigt keine freie Begründung.

## Verarbeitung

`POST /api/internal/applications` nimmt Kundenmerkmale entgegen. Zusätzliche Kunden-IDs, Policenreferenzen und Begründungen werden zurückgewiesen. Die Zuordnung wird in `customer_assignments` und `identity_decisions` protokolliert. Die Gründe entstehen im System.

Die interne Klärung verwendet `GET /api/internal/applications/{id}/identity` für Vorschläge und `POST /api/internal/applications/{id}/identity` mit `candidate_index` oder `create_new: true`. Die lokale Demo bildet keine Benutzerrollen ab. Für einen produktiven Kundenkanal ist ein eigener, fachlich geregelter interner Prüfprozess erforderlich.
