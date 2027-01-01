# Angebote

Teil von Schritt 18 im [Umsetzungsplan](../plaene/umsetzungsplan.md). Eine Beitragsberechnung lässt sich als Angebot speichern und später ohne erneute Eingabe in einen Antrag überführen.

## Abnahmekriterien

1. Ein Angebot hält Produktversion, Tarifangaben, Beginn, Zahlweise, Beitrag und Leistungen unveränderlich fest.
2. Wie lange es gilt, legt die [Produktversion](angebotsgueltigkeit.md) fest, längstens bis zum gewünschten Versicherungsbeginn. Die Demoprodukte geben 30 Tage vor. Ohne Regel gibt es kein Angebot.
3. Bei der Annahme fehlen nur noch Name, Anschrift, E-Mail und die [Zustimmungen zu den Unterlagen](vorvertragliche-unterlagen.md). Der Antrag übernimmt Angaben und Beitrag unverändert, auch wenn der Tarif inzwischen nicht mehr angeboten wird.
4. Aus einem Angebot entsteht höchstens ein Antrag, auch bei gleichzeitiger Annahme. Antrag und Annahme entstehen gemeinsam oder gar nicht.
5. Ein abgelaufenes Angebot bleibt gespeichert und lässt sich nicht annehmen.
6. Die Antragsprüfung läuft unverändert. Ein Angebot sagt keine Annahme zu.
7. Vor der Annahme ist kein Kunde bekannt. Es entsteht kein Kundendatensatz.

## Regeln `offer-demo-v1`

| Regel | Festlegung |
| --- | --- |
| Freigabe | Nur mit gültiger [Produktfreigabe](produktfreigabe.md) für den Vertriebsweg |
| Beginn | Ab heute und innerhalb der Tarifgültigkeit |
| Alter | Zum Versicherungsbeginn, wie im Antrag |
| Annahmeregeln | Lehnt die Produktversion die Angaben ab, entsteht kein Angebot |
| Vertragsgrenze | Erst im Antrag geprüft, weil vorher kein Kunde feststeht |
| Stand | Offen, angenommen oder abgelaufen, jeweils abgeleitet |
| Abgelehnter Antrag | Das Angebot bleibt verbraucht, ein neues ist möglich |

## Umsetzung

- `backend/modules/products/offer_rules.py` (Gültigkeit je Produktversion), `backend/modules/offers/service.py` (Stand), `repository.py` (Zugriff), `backend/database/offer_store.py` (Transaktionen). `backend/processes/policy_issuance/service.py` berechnet den Beitrag wie im Antrag.
- Migration v025: `offers` und `offer_acceptances`. Trigger halten Konditionen und Annahme fest.
- Die Annahme läuft in der Transaktion von `application_store.submit`. Der Antrag speichert seine eigene Berechnung in `application_calculations`.

## Oberfläche

- **Öffentlicher Auftritt:** In der [Antragsstrecke](../betrieb/oeffentlicher-auftritt.md) lässt sich der berechnete Beitrag als Angebot speichern. Der Link `#/angebot/{Referenz}` öffnet es wieder und führt mit den gespeicherten Angaben weiter.
- **Interne Steuerung → Neuanträge:** Angebote erstellen, einsehen und annehmen.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/public/offers` | `product`, `version`, `inputs`, `effective_at`, optional `payment_frequency` |
| GET | `/api/public/offers/{id}` | Offenes Angebot mit Alter statt Geburtsdatum, sonst nur Stand und Referenz |
| POST | `/api/public/offers/{id}/information` | Unterlagen zum Angebot |
| POST | `/api/public/offers/{id}/application` | `customer` ohne `postal_code`, `consents` |
| GET | `/api/internal/offers` | Die neuesten 100 mit Stand und Antrag |
| POST | `/api/internal/offers` | Wie öffentlich, zusätzlich `effective_until` |
| POST | `/api/internal/offers/{id}/application` | `customer` ohne `postal_code` |

## Datenschutz

- Ein Angebot enthält Postleitzahl und Geburtsdatum. Die Referenz ist zufällig und nicht erratbar. Wer den Link kennt, sieht das offene Angebot und kann es annehmen.
- Nicht angenommene Angebote gehören zu keiner Person. Der [Löschlauf](../recht/auskunft-loeschung.md) entfernt beide Angaben 90 Tage nach Ablauf, der Rest bleibt.
- Angenommene Angebote gehören zum Antrag und folgen dessen Frist.

## Grenzen

- Das Angebot wird nicht verschickt und nicht als Dokument erstellt. Geht der Link verloren, hilft nur die Sachbearbeitung.
- Eine Auskunft kann offene Angebote nicht zuordnen.
- Öffentliche Anfragen sind nicht begrenzt. Das gehört zu Schritt 19.
- Eine Dokumentation von Beratung und Bedarf fehlt. Gültigkeit und Texte sind Demoannahmen und rechtlich nicht geprüft.
