# Produkt- und Tariffreigabe

Schritt 78 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#78-produkt--und-tariffreigabe), dort stehen die Abnahmekriterien. Rechtlicher Hintergrund: Gutachten B39, N1 und N2. Regel `produktfreigabe-demo-v1`. Alle Gutachten sind von einer KI geschrieben und nicht juristisch geprüft.

Die Seite „Produktfreigabe“ (`/intern#/product-approval`) zeigt Stand, Kennzahlen und Unterlagen je Tarif.

## Wo eine Person nötig ist

| Aufgabe | Wer | Vorschrift |
| --- | --- | --- |
| Produktangaben, Tarifprüfung, Kennzahlen, Termine, Sperre | Regel | keine verlangt eine Person |
| Zielmarkt, Risiken und Grundlage beschreiben | Rolle `internal` | § 23 VAG |
| Stellung zum Tarif nehmen | Bestellte Person für die Versicherungsmathematik ([Schlüsselfunktion](../betrieb/schluesselfunktionen.md)), nicht wer die Unterlagen schrieb | § 31 VAG |
| Freigeben | Zwei Personen der Geschäftsleitung | § 23 VAG |
| Verkauf anhalten | Eine Person der Geschäftsleitung, weil ein Stopp Kunden schützt | eigene Festlegung |

## Stand eines Tarifs

Der Stand folgt aus den Einträgen und wird nicht gespeichert.

| Stand | Bedeutung |
| --- | --- |
| Im Verkauf | Eine Freigabe passt zum heutigen Inhalt. Sie gilt nur für die gewählten Vertriebswege. |
| Nicht freigegeben | Es gibt keine Freigabe. |
| Seit der Freigabe geändert | Leistungen, Beitrag, Annahmeregeln oder Fristen weichen vom freigegebenen Inhalt ab. |
| Verkauf angehalten | Erst eine Freigabe mit Unterlagen, die nach dem Stopp entstanden, hebt ihn auf. |

Außer bei „Im Verkauf“ entstehen kein Beitrag, kein Angebot, keine Unterlagen, kein Antrag und kein [Wechsel](tarifwechsel.md) in den Tarif. Der öffentliche Auftritt zeigt ihn nicht. Verträge laufen weiter, auch ihre Verlängerung. [Gespeicherte Angebote](angebote.md) bleiben annehmbar.

## Neue und vorhandene Bestände

- **Vorhanden:** Die Migration v062 übernimmt die verkauften Versionen ohne Prüfung. Sie sind nach 90 Tagen erstmals zu prüfen.
- **Neu angelegt** durch den Server oder den Tageslauf: Die Übernahme zählt nicht. Jeder Tarif braucht vor dem ersten Angebot eine Freigabe. Den Merker dafür setzen die [Datenschutz-Nachweise](../recht/datenschutz-nachweise.md#neue-bestände).

So gibt ein neuer Bestand den ersten Tarif frei: zwei Konten mit der Rolle `management` anlegen, die Versicherungsmathematik unter „Leitung und Beschlüsse“ besetzen, Unterlagen speichern, Stellung nehmen, vorlegen, zweimal zustimmen.

## Prüfung des Tarifs

Die App prüft die gesetzlichen Mindestanforderungen, positive Beiträge in jeder Kombination und Sprünge über 30 % zwischen benachbarten Gruppen. Hinweise stehen im Wortlaut des Beschlusses. Hängt der Beitrag vom Alter ab, erinnert das Formular an § 20 Abs. 2 AGG.

## Kennzahlen und neue Prüfung

Der Lauf `product-monitoring` misst jedes Produkt einmal im Monat über zwölf volle Monate. Unter der Mindestmenge gibt es einen Wert, aber keine Abweichung.

| Kennzahl | Abweichung | Mindestmenge |
| --- | --- | --- |
| Schadenaufwand je verdientem Beitrag | über 100 % | 20 Verträge |
| Schadenaufwand je verdientem Beitrag | unter 20 % | 200 Verträge |
| Schäden ohne Leistung | über 40 % | 10 Entscheidungen |
| Abgelehnte Anträge | über 30 % | 20 Anträge |
| Widerrufe je neuem Vertrag | über 15 % | 20 Verträge |
| Kündigungen durch Kunden je Vertrag | über 20 % | 20 Verträge |
| Einsprüche und Beschwerden je Vertrag | über 5 % | 20 Verträge |

Der [Arbeitskorb](../betrieb/arbeitskorb.md) verlangt eine neue Prüfung bei einer Abweichung und 30 Tage vor Ablauf eines Jahres. Der Verkauf läuft dabei weiter. Wer trotz Abweichung freigibt, nimmt sie hin. Sie meldet sich erst wieder, wenn sie um ein Viertel schlechter wird.

## Für Entwickler

- `backend/modules/product_approval/`: `rules.py` (Fristen, Grenzen), `dossier.py` (Inhalt, Prüfsumme, Tarifprüfung), `journal.py` (Stand des Verkaufs), `metrics.py`. Zugriff über `backend/database/product_approval_store.py`.
- Migration v062: `product_dossiers`, `product_opinions`, `product_adoptions`, `product_stops`, `product_metrics`. Alle Einträge sind unveränderlich.
- `tests/test_produktfreigabe.py` hält die Prüfsummen der verkauften Versionen fest. Schlägt dieser Test fehl, würde die Änderung den Verkauf in jedem Bestand sperren. Neue Inhalte gehören in eine neue Produktversion.
- Schnittstellen: `GET /api/internal/product-approval`, `POST …/dossiers`, `…/dossiers/{id}/opinion`, `…/dossiers/{id}/submit`, `…/stops`.

## Grenzen

- Der Antrag prüft den Zielmarkt nicht, er ist nur gespeichert.
- Alle Fristen und Grenzen sind eigene Festlegungen ohne statistische Grundlage.
- Kennzahlen gelten je Produkt, nicht je Version.
- Die europäische Verordnung zur Produktfreigabe fehlt in der Rechtsdatenbank.
