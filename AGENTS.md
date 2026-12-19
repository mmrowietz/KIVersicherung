# Projektrichtlinien

- Das Backend modular aufbauen: fachliche Zuständigkeiten klar trennen, Module über nachvollziehbare Schnittstellen verbinden und unnötige Abhängigkeiten vermeiden.
- Bewährte Vorgehensweisen beim Programmieren beachten: verständlichen, wartbaren und konsistenten Code schreiben, Eingaben validieren und Fehler nachvollziehbar behandeln.
- Git für die Versionierung verwenden. Für neue Funktionen und Erweiterungen eigenständig einen Feature-Branch erstellen und Änderungen dort entwickeln.
- Für neue Funktionen und relevante Fehlerbehebungen passende Tests schreiben. Vor dem Merge in `main` alle betroffenen Tests ausführen; nur mergen, wenn sie bestanden sind. Testergebnisse und nicht ausgeführte Prüfungen transparent angeben.
- Bei größeren Funktionen vor der Umsetzung die erwarteten Ergebnisse und Akzeptanzkriterien festhalten.
- Personenbezogene oder vertrauliche Echtdaten nicht in Beispielen, Tests oder Logs verwenden. Zugangsdaten und andere Geheimnisse nicht ins Repository schreiben.
- Bei relevanten Änderungen die Dokumentation aktuell halten, insbesondere Startanleitung, API-Beschreibungen und betroffene Architekturentscheidungen.
- Änderungen und Commits auf einen klaren Zweck beschränken. Größere Architekturentscheidungen kurz dokumentieren.
- Den Nutzer gezielt nach fehlenden Informationen oder Entscheidungen fragen, wenn diese nötig sind, um Best Practices einzuhalten oder die Aufgabe sicher und passend umzusetzen. Bis dahin unabhängige Arbeit fortsetzen.
- Lege Wissensdateien and und pflege sie. Sie dienen dazu, es KI Agenten vereinfachen, das Projekt zu verstehen und sind entsprechend zu designen. Sie müssen nicht von menschen gelesen werden.
- Update nach jedem Entwicklungsschritt die wissensdateien
- Aktualisiere nach jedem Entwicklungsschritt die Dokumentation
- Fachliche Daten und Ereignisse vollständig und historisiert speichern, unabhängig von automatisierten Folgeaktionen. Automatisierungen entscheiden anhand versionierter Regeln. Entscheidungen und Ergebnisse nachvollziehbar protokollieren.
- Informationen, die durch Prozesse entstehen, strukturiert und historisiert in einer Datenbank abbilden. Bei jeder Beitragsberechnung im Antrag die Eingaben, Produktversion, Ergebnisse und den Zeitpunkt speichern. Frühere Berechnungen bleiben erhalten.
