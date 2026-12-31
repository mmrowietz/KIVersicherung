# Kundenverwaltung

Zuständigkeit: Kundenprofile, Kontakte, Adressen und Kommunikationshistorie. Kundinnen und Kunden werden über eine stabile Kunden-ID von anderen Modulen referenziert.

`mail_hints.py` hält fest, ob ein Kunde Hinweise per E-Mail möchte, und protokolliert jeden Versuch. Den Ablauf führt `backend/database/mail_store.py` aus.

`triage.py`, `message_journal.py` und `triage_cases.py` markieren eilige Nachrichten und ordnen sie ein, siehe `docs/betrieb/post-mit-ki.md`.
