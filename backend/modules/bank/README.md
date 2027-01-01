# Zahlungsverkehr

Zuständigkeit: Kontoauszüge, Zuordnung von Umsätzen, Zahlungsaufträge und täglicher Abgleich. Gebucht wird in `backend/modules/billing/` und `backend/modules/claims/`.

`statement_file.py` liest und prüft Auszüge, `matching.py` ordnet Umsätze zu, `orders.py` führt Zahlungsaufträge, `reconciliation.py` vergleicht Bank und Buchung, `journal.py` führt das Protokoll. Abläufe stehen in `backend/database/bank_store.py` und `payout_store.py`, siehe `docs/zahlung/zahlungsverkehr.md`.
