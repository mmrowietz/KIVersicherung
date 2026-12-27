# Texte der Gutachten

Je Gutachten eine Datei `<kennung>.toml`, etwa `b12.toml`. Aufbau und Regeln stehen in `modules/law_compliance_reporting/legal/opinions.py`, der Zuschnitt in `../scope.py`.

Prüfen, ohne zu speichern: `python3 -m backend.jobs.legal_opinions --check B12`. Der Befehl nennt auch die Prüfsumme für `subject`.

Reiner Text ohne Auszeichnung: Die Webapp macht aus jeder Zeile einen Absatz und aus `[1]` einen Link zum Beleg.
