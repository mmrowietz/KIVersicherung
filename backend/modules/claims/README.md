# Schadenmanagement

Zuständigkeit: Schadenmeldungen, Fallbearbeitung, benötigte Unterlagen und nachvollziehbare Entscheidungen. Jeder Schaden verweist auf Kunde und Vertrag.

- `models.py`: Eingaben und ihre Prüfung
- `service.py`: Deckungsprüfung zum Schadentag
- `decisions.py`: Entscheidungen je Teilschaden und Leistungsgrenze
- `payments.py`: Zahlungen, Freigabe und Rückzahlungen
- `reserves.py`: Reserve je Teilschaden
- `repository.py`: Protokoll, abgeleiteter Stand und Ansichten

Transaktionen stehen in `backend/database/claim_store.py`. Regeln und Grenzen: `docs/schadenmeldung.md`, `docs/schadenentscheidung.md`, `docs/schadenreserven.md` und `docs/schadenzahlung.md`. Die geplante automatische Auswertung der Angaben: `docs/schadenauswertung.md`.
