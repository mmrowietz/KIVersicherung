# Schadenmanagement

Zuständigkeit: Schadenmeldungen, Fallbearbeitung, benötigte Unterlagen und nachvollziehbare Entscheidungen. Jeder Schaden verweist auf Kunde und Vertrag.

- `models.py`: Eingaben und ihre Prüfung
- `service.py`: Deckungsprüfung zum Schadentag
- `repository.py`: Protokoll und Ansichten

Transaktionen stehen in `backend/database/claim_store.py`. Regeln und Grenzen: `docs/schadenmeldung.md`. Die geplante automatische Auswertung der Angaben: `docs/schadenauswertung.md`.
