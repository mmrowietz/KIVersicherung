# Gültigkeit von Angeboten je Produkt

Stand 26. Dezember 2026. **Status: umgesetzt** mit Schritt 27, Eintrag `AP-36` in der [Änderungsplanung](aenderungsplanung.md).

## Ausgangslage

Vorher galten alle Angebote 30 Tage, längstens bis zum gewünschten Beginn. Die Zahl stand zentral in `backend/modules/offers/service.py` (`offer-demo-v1`) und nicht beim Produkt.

## Abnahmekriterien

1. Jede Produktversion legt ihre Angebotsregel mit Version und Gültigkeit in Tagen fest. Ohne Regel lässt sich zu dieser Version kein Angebot erstellen.
2. Zwei Versionen können verschiedene Gültigkeiten haben. Ein Angebot richtet sich nach seiner Version.
3. Die Grenze „längstens bis zum Beginn“ gilt für alle Produkte.
4. Bestehende Angebote behalten ihr gespeichertes Ende.
5. Produktseite, technische Produktansicht und Angebot nennen die Gültigkeit.

## Umsetzung

- `ProductVersion.offer_rules` (`backend/modules/products/offer_rules.py`) enthält Version und Tage, wie die übrigen Regeln (`renewal_rules`, `termination_terms`). Die drei Demoversionen tragen 30 Tage unter `phv-offer-demo-v1`.
- Produktversionen stehen im Code, nicht in der Datenbank. Eine Migration ist nicht nötig.
- `offer_store.py` liest die Regel der angebotenen Version. Die zentrale Konstante ist entfallen. Jedes Angebot speichert sein Ende und seine Regelversion.
- Die Regel gehört zu den Prüfgegenständen der [Rechtsdatenbank](rechtsdatenbank.md). Ändert sie sich, gilt ein Befund zu ihr als veraltet.
- Tests: `tests/test_angebote.py`, `tests/product-catalog.test.mjs`.

## Grenzen

Verlängern lässt sich ein Angebot nicht. Nach Ablauf entsteht ein neues mit dem dann gültigen Beitrag. Bindefrist und Texte sind nicht juristisch geprüft.
