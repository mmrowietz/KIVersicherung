# Schadenmanagement

Zuständigkeit: Schadenmeldungen, Fallbearbeitung, benötigte Unterlagen und nachvollziehbare Entscheidungen. Jeder Schaden verweist auf Kunde und Vertrag.

- `models.py`: Eingaben und ihre Prüfung
- `service.py`: Deckungsprüfung zum Schadentag
- `decisions.py`: Entscheidungen je Teilschaden und Leistungsgrenze
- `payments.py`: Zahlungen, Freigabe und Rückzahlungen
- `reserves.py`: Reserve je Teilschaden
- `repository.py`: Protokoll, abgeleiteter Stand und Ansichten

Transaktionen stehen in `backend/database/claim_store.py`. Regeln und Grenzen: `docs/schaden/schadenmeldung.md`, `docs/schaden/schadenentscheidung.md`, `docs/schaden/schadenreserven.md` und `docs/schaden/schadenzahlung.md`. Auswertung mit KI (`analysis.py` Regeln, `analysis_cases.py` Prüffälle, `analysis_journal.py` Tabellen): `docs/schaden/schadenauswertung.md`.
