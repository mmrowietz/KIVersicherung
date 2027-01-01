# Einsprüche

Zuständigkeit: Einsprüche und Beschwerden mit Frist, zuständiger Person, Schutz vor Nachteilen, Bewertung und Entscheidung. Das Modul kennt nur Art und Kennung der angefochtenen Entscheidung, keine Vertrags- oder Schadentabellen.

- `journal.py`: Regeln, unveränderliches Protokoll, abgeleiteter Stand und Schutzwirkung
- `checkpoints.py`: versionierte Prüfpunkte je Art der Entscheidung mit Rechtsgrundlage
- `assessments.py`: Bewertungen, Entscheidungen und ihre Voraussetzungen
- `proceedings.py`: Verfahren vor Schlichtung, Aufsicht und Gericht mit Fristen, Kosten und Reserve
- `letters.py`, `letter_journal.py`, `letter_cases.py`: Schreiben, mögliche Fristen und Prüffälle, siehe `docs/betrieb/post-mit-ki.md`

`backend/database/dispute_decisions.py` ermittelt die anfechtbaren Entscheidungen, `backend/database/dispute_store.py` führt Eingang und Zuständigkeit aus. `dispute_review.py` bewertet und entscheidet, `dispute_evidence.py` stellt Tatsachen und Fundstellen zusammen, `dispute_remedies.py` führt Abhilfen über vorhandene Vorgänge aus. `proceeding_store.py` führt Verfahren. Regeln und Grenzen: `docs/schaden/einsprueche.md`, `docs/schaden/einspruch-entscheidung.md` und `docs/schaden/verfahren.md`.
