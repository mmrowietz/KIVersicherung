# Gültigkeit von Angeboten je Produkt

Stand 26. Dezember 2026. **Status: Entwurf, noch nicht freigegeben.** Eintrag `AP-36` in der [Änderungsplanung](aenderungsplanung.md), Umsetzung in Schritt 27.

## Ausgangslage

Alle Angebote gelten 30 Tage, längstens bis zum gewünschten Beginn. Die Zahl steht zentral in `backend/modules/offers/service.py` (`offer-demo-v1`) und nicht beim Produkt. Jedes Angebot speichert sein Ende und seine Regelversion.

## Abnahmekriterien

1. Jede Produktversion legt ihre Angebotsregel mit Version und Gültigkeit in Tagen fest. Ohne Regel lässt sich zu dieser Version kein Angebot erstellen.
2. Zwei Versionen können verschiedene Gültigkeiten haben. Ein Angebot richtet sich nach seiner Version.
3. Die Grenze „längstens bis zum Beginn“ gilt für alle Produkte.
4. Bestehende Angebote behalten ihr gespeichertes Ende.
5. Produktseite, technische Produktansicht und Angebot nennen die Gültigkeit.

## Umsetzung

- `ProductVersion` erhält `offer_rules`, wie die übrigen Regeln (`renewal_rules`, `termination_terms`). Die drei Demoversionen erhalten 30 Tage, das Verhalten bleibt zunächst gleich.
- Produktversionen stehen im Code, nicht in der Datenbank. Eine Migration ist nicht nötig.
- `offer_store.py` liest die Regel der angebotenen Version. Die zentrale Konstante entfällt.
- Anzupassen: `operations.py`, `docs/angebote.md`, `knowledge/project.json`, `tests/test_angebote.py`.

## Grenzen

Verlängern lässt sich ein Angebot nicht. Nach Ablauf entsteht ein neues mit dem dann gültigen Beitrag. Bindefrist und Texte sind nicht juristisch geprüft.
