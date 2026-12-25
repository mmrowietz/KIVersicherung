# Kundenverwaltung

Zuständigkeit: Kundenprofile, Kontakte, Adressen und Kommunikationshistorie. Kundinnen und Kunden werden über eine stabile Kunden-ID von anderen Modulen referenziert.

`mail_hints.py` hält fest, ob ein Kunde Hinweise per E-Mail möchte, und protokolliert jeden Versuch. Den Ablauf führt `backend/database/mail_store.py` aus.
