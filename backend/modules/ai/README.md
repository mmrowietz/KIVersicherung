# KI-Unterstützung

Zuständigkeit: gemeinsame Regeln für den Zugang aller KI-Anwendungen zu Sprachmodellen. `register.py` nennt Anwendungen mit Datenklasse, Wege und Schalter, `rules.py` entscheidet über Datenklasse, Schalter und Monatsbudget, `contract.py` beschreibt Antwort und Fehler, `masking.py` schwärzt bekannte Angaben und erkennt Hinweise auf Gesundheit. Das Modul kennt weder Netz noch Datenbank. Gesendet wird in `backend/jobs/models/`, protokolliert in `backend/database/ai_store.py`. Siehe `docs/ki/modellzugang.md`.

Ausgaben eines Modells sind Vorschläge und bleiben durch Menschen oder feste Regeln überprüfbar.
