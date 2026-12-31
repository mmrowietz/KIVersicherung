# Produktbasierte Antragsprüfung

## Abnahme

- Jede Produktversion definiert eine versionierte Prüfregelmenge mit Annahme- und Ablehnungsentscheidung sowie einer Höchstzahl aktiver Verträge.
- Ein Antrag wird direkt eingereicht und anhand seiner Produktversion geprüft. Entwürfe gibt es nicht. Ein [Angebot](angebote.md) kann vorausgehen.
- Prüfung und Begründung werden historisiert. Die Policierung prüft zeitabhängige Grenzen erneut.
- Statuswechsel sind nachvollziehbar. Abgelehnte Anträge können nicht policiert werden.
- Tests prüfen Produktpflichtfelder, Regeln, Status und parallele Annahmen.

Die Regeln des Demotarifs sind fiktive Beispiele und benötigen fachliche Freigabe.

## Ablauf

Ein Antrag wird sofort eingereicht und geprüft. Die Statusfolge lautet `submitted`, gegebenenfalls `identity_review` und anschließend `accepted` oder `rejected`. Bei der Policierung folgt `issued`. Der [automatische Abschluss](automatischer-abschluss.md) führt diese Schritte ohne Mitarbeitende aus und kennt zusätzlich `start_confirmation` und `expired`. Die Vertragsgrenze wird vor der Policierung erneut geprüft. Bei einem zwischenzeitlichen Konflikt wird der Antrag abgelehnt.

Die Statushistorie steht in `application_decisions`. Frühere technische Statusintervalle werden geschlossen. Prüfdetails enthalten Produktversion, geprüfte Regel-IDs und Treffer. Die Regelversion und die Vertragsgrenze werden mit jeder Entscheidung gespeichert.

## Produktdefinition

`ProductVersion` verlangt `AcceptanceRules`. Sie enthalten eine Version, die Sparte, die Höchstzahl aktiver Verträge, geordnete Regeln und eine begründete Standardentscheidung. Die erste passende Regel entscheidet. Die Produktversionen und Beitragsfunktionen werden in `backend/modules/products/catalog.py` registriert. Neue Produktversionen brauchen eine neue Regeldefinition. Historische Versionen bleiben für bestehende Anträge auflösbar.

Die fiktiven Tarife `demo-2` bis `demo-4` lehnen zur Demonstration ab Alter 90 ab. Die frühere Version `demo-1` erhält eine Kompatibilitätsregel entsprechend der bisherigen Prüfung. Sie steht für neue Anträge nicht zur Auswahl. Die Altersgrenze ist eine frei gewählte Demo-Annahme und benötigt fachliche Entscheidung vor einer realen Verwendung.

## Schnittstellen

- `GET /api/internal/products/versions` zeigt Produktversionen und Prüfregeln.
- `GET /api/internal/applications/{id}/decisions` liefert die Status- und Prüfhistorie.
- `POST /api/internal/applications` reicht den Antrag direkt ein. Optional wählen `product` und `version` eine für Neuanträge freigegebene Version aus.

Unter **Produkte & Tarife** sind die Regeln sichtbar. Unter **Neuanträge** zeigt **Prüfhistorie anzeigen** die Entscheidungen. Es gibt keinen Entwurfsstatus.
