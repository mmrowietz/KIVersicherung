# Automatischer Abschluss

Schritt 21, erster Teil (Anforderung A1, Entscheidung E19 vom 25. Dezember 2026). Aus einem Antrag wird nach Regeln ein Vertrag oder ein begründetes Ende, ohne dass Mitarbeitende eingreifen. Vorher zeigt das Formular die [Unterlagen](vorvertragliche-unterlagen.md) und holt die Zustimmungen ein, mit dem Vertrag entsteht die [Einladung ins Portal](../kunden/portalzugang.md).

## Abnahmekriterien

1. Ein zulässiger Antrag führt ohne weiteren Schritt zu Vertrag, Versicherungsschein und Rechnung. Das gilt öffentlich, intern und aus einem Angebot.
2. Kein Antrag ergibt zwei Verträge, auch nicht bei gleichzeitigen oder wiederholten Aufrufen.
3. Unklare Identität löst eine Regel: Nachweis durch den Kunden, sonst feste Folge nach 14 Tagen.
4. Öffentliche Antworten sind für bekannte und unbekannte Personen gleich.
5. Kein Vertrag beginnt vor dem Tag seiner Erstellung. Verschiebt sich der Beginn, bestätigt der Kunde ihn mit dem neuen Beitrag.
6. Code nur als Hashwert, fünf Fehlversuche, letzter Tag der Frist zählt noch.
7. Ein technischer Fehler ändert nichts am Bestand. Der Tageslauf wiederholt den Schritt.
8. Jede Entscheidung nennt Regel, Version, Ergebnis und Grund. Abgelehnte und beendete Anträge erhalten ein Schreiben.
9. Offene Altanträge werden nicht still zu Verträgen.

## Ablauf

Regeln `application-conclusion-demo-v1` in `backend/modules/customers/proofs.py`.

```text
Antrag -> Person eindeutig? -> Annahmeregeln, Vertragsgrenze -> Beginn ab heute? -> Vertrag
             |                        |                             |
             Nachweis, 14 Tage        Schreiben mit Grund           Bestätigung des neuen Beginns, 14 Tage
```

| Ergebnis der Suche nach Bestandskunden | Regel |
| --- | --- |
| Kein Treffer | Neuer Kunde |
| Ein aktueller Volltreffer | Zuordnung zum Kunden |
| Teiltreffer oder abweichendes Geburtsdatum, Antwort „noch kein Kunde“ | Sofort eigener neuer Kunde |
| Dasselbe, Antwort „bereits Kunde“ | Nachweis. Ohne ihn nach 14 Tagen eigener neuer Kunde |
| Alle Angaben entsprechen einem früheren Stand oder mehreren Kunden | Nachweis, unabhängig von der Antwort. Ohne ihn endet der Antrag |

**Nachweis:** Der Kunde ordnet den Antrag im Portal seinem Konto zu oder gibt einen Code ein. Der Code geht nur an die gespeicherte Anschrift und nur, wenn genau ein Bestandskunde zur Person passt: gleicher Vorname, gleicher Nachname oder gleiches Geburtsdatum, dazu gleiches Geburtsdatum, gleiche E-Mail oder gleiche Anschrift. So erhalten weder Mitbewohner noch Namensvettern Post. Ein abweichendes Geburtsdatum schließt den Nachweis aus.

**Beginn:** Ein neuer Antrag beginnt frühestens heute. Liegt der Beginn beim Abschluss in der Vergangenheit, ist der nächste Tag der neue Beginn. Der Beitrag wird dafür neu berechnet und vor der Bestätigung genannt. Ohne Bestätigung endet der Antrag nach 14 Tagen.

**Altanträge** aus der Zeit vor dieser Regel erhalten mit dem nächsten Tageslauf eine Anfrage und enden ohne Bestätigung nach 14 Tagen. Altanträge ohne Kunden bleiben in der internen Zuordnung.

**Schritte:** Jeder Schritt ist eine eigene Transaktion, siehe `backend/database/conclusion_store.py`. Nach dem Antrag laufen alle Schritte sofort. Der Lauf `application-conclusion` im [Tageslauf](../betrieb/tageslauf.md) führt Fristabläufe und gescheiterte Schritte aus. Ist der Ablauf [angehalten](../betrieb/aufsicht-automatik.md), wird ein neuer Antrag nur gespeichert (`submitted`) und erst später geprüft.

## Bedienung und API

- **Öffentlich:** Das Antragsformular fragt „Sind Sie bereits Kunde bei uns?“. **Antrag bestätigen** steht neben **Neuen Antrag stellen** auf der Startseite und unter **Antrag**. Dort gibt der Kunde Antragsnummer und Code ein.
- **Kundenportal:** **Meine Daten** > **Antrag zuordnen**.
- **Interne Steuerung:** Die Antragsliste zeigt Stand, Schreiben ohne Code und mögliche doppelte Kunden. Mitarbeitende können eine Identität im Einzelfall selbst klären, der Abschluss läuft danach weiter.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/public/applications`, `/api/internal/applications`, `…/offers/{id}/application` | zusätzlich `existing_customer`, ohne Angabe `false`, und `consents` (öffentlich Pflicht) |
| POST | `/api/public/applications/{id}/confirmation` | `code`, bei neuem Beginn `effective_at` |
| POST | `/api/customer/applications/{id}/confirmation` | bei neuem Beginn `effective_at` |
| GET | `/api/internal/applications/{id}/letters` | Schreiben ohne Code |

Die Bestätigung liefert `confirm_start` mit Beginn und Beitrag, solange der Kunde ihnen noch zustimmen muss. Er wiederholt die Anfrage dann mit diesem Datum.

## Daten

| Tabelle | Inhalt |
| --- | --- |
| `application_intakes` | Kanal, Antwort auf die Frage nach dem Kundenkonto, Regelversion |
| `application_inquiries`, `application_inquiry_results`, `application_inquiry_attempts` | Anfragen mit Hashwert und Frist, Ergebnis, Fehlversuche |
| `application_letters` | Schreiben zum Antrag, ohne Code |
| `application_start_changes` | alter und neuer Beginn mit der zugehörigen Berechnung |

Migration v031 legt sie an. Einträge sind unveränderlich, je Antrag ist höchstens eine Anfrage offen. Personenbezogene Texte überschreibt nur der [Löschlauf](../recht/auskunft-loeschung.md).

## Übergangslösung: Postablage

Schreiben mit Code liegen als Datei in `data/postausgang/` und sind nur für das Betriebssystemkonto des Servers lesbar. Der Ordner gehört nicht ins Repository. Eine Datei verschwindet, sobald die Anfrage erledigt ist.

- **Zielsystem:** Druck- und Versanddienstleister mit verschlüsselter Übergabe
- **Auslöser:** Betrieb mit echten Kunden
- **Schnittstelle:** `post()` und `discard()` in `backend/modules/documents/outbox.py`
- **Migration:** keine, offene Codes laufen nach 14 Tagen ab
- **Abnahme:** Code steht in keiner Datenbank und keinem Protokoll, ein Übergabefehler nimmt die Anfrage zurück, Zustellung nur an die gespeicherte Anschrift

## Grenzen

- Es können doppelte Kunden entstehen. Der Kunde führt sie im Portal selbst zusammen, siehe [weiteren Vertrag zuordnen](../kunden/portalzugang.md#regeln-portal-access-demo-v1).
- Höchstens drei offene Codes gehen an denselben Kunden, damit Anträge Dritter keine Postflut auslösen. Danach bleibt der Nachweis im Portal.
- Wer alle aktuellen Angaben einer Person kennt, kann in ihrem Namen einen Antrag stellen. Dagegen hilft der Widerruf. Eine Prüfung der E-Mail-Adresse fehlt noch.
- Die Dauer der Antwort ist nicht angeglichen. Für den öffentlichen Betrieb gehört der Abschluss in eine Warteschlange hinter der Eingangsbestätigung, zusammen mit einer Begrenzung der Anfragen.
- Schreiben zum Antrag haben noch keinen Versandnachweis wie [Vertragsdokumente](../betrieb/dokumentenversand.md).
