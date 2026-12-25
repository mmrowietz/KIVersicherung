# Einsprüche

Zuständigkeit: Aufnahme von Einsprüchen und Beschwerden mit Frist, zuständiger Person und Schutz vor Nachteilen. Das Modul kennt nur Art und Kennung der angefochtenen Entscheidung, keine Vertrags- oder Schadentabellen.

- `journal.py`: Regeln, unveränderliches Protokoll, abgeleiteter Stand und Schutzwirkung

`backend/database/dispute_decisions.py` ermittelt die anfechtbaren Entscheidungen, `backend/database/dispute_store.py` führt die Transaktionen aus. Regeln und Grenzen: `docs/einsprueche.md`.
