# Rechnungen und Zahlungen

Zuständigkeit: Beiträge, Fälligkeiten, Rechnungen, Zahlungseingänge und Erstattungen. Buchungen gehören zu einem Vertrag. `service.py` erstellt Rechnungen, `payments.py` führt das Zahlungsjournal und leitet offene Posten ab, `dunning.py` führt Mahnverfahren und Mahnsperren, `refunds.py` Aufträge zur Auszahlung von Guthaben. Kontoauszüge und Zahlungsaufträge liegen in `backend/modules/bank/`, siehe `docs/zahlung/zahlungsverkehr.md`.
