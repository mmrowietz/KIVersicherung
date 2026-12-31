# Projektrichtlinien

- Das Backend modular aufbauen: fachliche Zuständigkeiten klar trennen, Module über nachvollziehbare Schnittstellen verbinden und unnötige Abhängigkeiten vermeiden.
- Bewährte Vorgehensweisen beim Programmieren beachten: verständlichen, wartbaren und konsistenten Code schreiben, Eingaben validieren und Fehler nachvollziehbar behandeln.
- Git für die Versionierung verwenden. Für neue Funktionen und Erweiterungen eigenständig einen Feature-Branch erstellen und Änderungen dort entwickeln.
- Für neue Funktionen und relevante Fehlerbehebungen passende Tests schreiben. Vor dem Merge in `main` alle betroffenen Tests ausführen; nur mergen, wenn sie bestanden sind. Testergebnisse und nicht ausgeführte Prüfungen transparent angeben.
- Bei größeren Funktionen vor der Umsetzung die erwarteten Ergebnisse und Akzeptanzkriterien festhalten.
- Pläne nennen je Schritt, welche KI-Modelle mit welchem Aufwand (etwa niedrig, mittel, hoch) dafür geeignet sind, mit kurzer Begründung. Beim Abarbeiten vor jedem Schritt darauf hinweisen, welche Modelle und welcher Aufwand passen, und die Einschätzung an den aktuellen Modellstand anpassen.
- Bei jedem Vorschlag für den nächsten Schritt (Plan, Antwort, Projektstand) ein Modell mit Aufwand und kurzer Begründung nennen, auch wenn niemand danach fragt.
- Personenbezogene oder vertrauliche Echtdaten nicht in Beispielen, Tests oder Logs verwenden. Zugangsdaten und andere Geheimnisse nicht ins Repository schreiben.
- Bei relevanten Änderungen die Dokumentation aktuell halten, insbesondere Startanleitung, API-Beschreibungen und betroffene Architekturentscheidungen.
- Änderungen und Commits auf einen klaren Zweck beschränken. Größere Architekturentscheidungen kurz dokumentieren.
- Den Nutzer gezielt nach fehlenden Informationen oder Entscheidungen fragen, wenn diese nötig sind, um Best Practices einzuhalten oder die Aufgabe sicher und passend umzusetzen. Bis dahin unabhängige Arbeit fortsetzen.
- Lege Wissensdateien and und pflege sie. Sie dienen dazu, es KI Agenten vereinfachen, das Projekt zu verstehen und sind entsprechend zu designen. Sie müssen nicht von menschen gelesen werden.
- Update nach jedem Entwicklungsschritt die wissensdateien
- Den Stand von Schritten, Entscheidungen und Ideen nur in `backend/project_status/stand.toml` pflegen und danach `python3 -m backend.project_status --write` ausführen, siehe `docs/aenderungsplanung.md`.
- Aktualisiere nach jedem Entwicklungsschritt die Dokumentation
- Für neue oder geänderte Prozesse die Datenbankspezifikation je Schritt und den Datenbestandskatalog aktualisieren. Katalogisierte Prozesse nutzen `database_spec.py`, weitere Abläufe `operations.py`. Geplante und umgesetzte Zugriffe kennzeichnen und die Spezifikationsprüfung ausführen.
- Fachliche Daten und Ereignisse vollständig und historisiert speichern, unabhängig von automatisierten Folgeaktionen. Automatisierungen entscheiden anhand versionierter Regeln. Entscheidungen und Ergebnisse nachvollziehbar protokollieren.
- Alle Systeme so weit automatisieren, wie es gesetzlich erlaubt ist. Sie arbeiten ohne menschliches Eingreifen. Schreibt das Gesetz einen Menschen oder eine Kontrolle vor, wird die Beteiligung auf das nötige Maß begrenzt. Sie bleibt dabei wirksam: Wer entscheidet, sieht alle Angaben und kann das Ergebnis ändern. Neue und geänderte Prozesse nennen die Vorschrift, die einen Menschen verlangt, oder begründen, warum keiner nötig ist, siehe `docs/recht/automatisierungsgutachten.md`.
- Geschäftsvorfälle (etwa Kündigung oder Todesfall) und ihre Folgen zentral im Vorgangskatalog definieren, je Sparte und Produktversion. Abläufe führen die dort definierten Folgen aus, siehe `docs/betrieb/vorgangskatalog.md`.
- Informationen, die durch Prozesse entstehen, strukturiert und historisiert in einer Datenbank abbilden. Bei jeder Beitragsberechnung im Antrag die Eingaben, Produktversion, Ergebnisse und den Zeitpunkt speichern. Frühere Berechnungen bleiben erhalten.

## Skalierbarkeit und Technologieentscheidungen

- Prozesse, Datenmodelle und Schnittstellen müssen auf den Betrieb einer realen Versicherung mit öffentlichem Webauftritt auslegbar sein. Bei Änderungen gleichzeitige Nutzung, wachsende Datenmengen und fachliche Historien berücksichtigen.
- Zeitgemäße, etablierte Technologien anhand aktueller offizieller Dokumentation und der Projektanforderungen bewerten. Den Stand und die Gründe der Entscheidung festhalten.
- Kostenfreie lokale Entwicklung bleibt möglich. Wenn das geeignete Zielsystem Kosten oder zusätzliche Betriebsinfrastruktur verursacht, eine geeignete lokale Lösung mit klaren Schnittstellen einsetzen.
- Für jede solche Übergangslösung das Zielsystem, die Wechselabsicht, den Auslöser, betroffene Schnittstellen, Datenmigration und Abnahmetests dokumentieren. Fachlogik von konkreter Infrastruktur trennen.
- Skalierungsentscheidungen anhand messbarer Anforderungen treffen. Fehlende Last-, Verfügbarkeits- und Kostenziele beim Nutzer erfragen, sobald sie eine Entscheidung beeinflussen.
- Keine zusätzliche verteilte Infrastruktur ohne begründeten Bedarf einführen. Architekturentscheidungen und offene Annahmen bei Änderungen aktualisieren.
