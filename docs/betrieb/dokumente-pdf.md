# Dokumente als PDF

Schritt 14 im [Umsetzungsplan](../plaene/umsetzungsplan.md), Teil 2. Jedes gespeicherte Dokument lässt sich als PDF herunterladen.

## Abnahmekriterien

1. Das PDF enthält den gespeicherten Text vollständig und unverändert, auch Umlaute und Namen mit anderen lateinischen Zeichen.
2. Jede Seite nennt die Prüfsumme des gespeicherten Textes und die Seitenzahl.
3. Passt der gespeicherte Text nicht zu seiner Prüfsumme, entsteht kein PDF.
4. Kunden rufen nur eigene Dokumente ab. Interne Schreiben, etwa zu einem Todesfall, bleiben ihnen verborgen.
5. Wiederholte Abrufe liefern mit derselben Bibliotheksversion dieselbe Datei.
6. Ohne PDF-Bibliothek läuft die App weiter, nur der Abruf meldet, dass PDF nicht verfügbar ist.

## Installation

Die App braucht dafür das Paket `fpdf2`. Unter Ubuntu und Debian:

```bash
sudo apt install python3-fpdf
```

In einer eigenen Python-Umgebung:

```bash
python3 -m pip install -r requirements.txt
```

Danach den Server neu starten.

## Umsetzung

- `backend/modules/documents/pdf.py` setzt ein gespeichertes Dokument als PDF. Der Rest der App kennt die Bibliothek nicht.
- `GET /api/{internal|customer}/policies/{id}/documents/{dokument}/pdf` liefert die Datei als Download. Fehlt die Bibliothek oder stimmt die Prüfsumme nicht, antwortet die Route mit 503.
- Oberfläche: **Rechnungen und Dokumente** zeigt je Dokument eine Schaltfläche.
- `requirements.txt` nennt die Laufzeitabhängigkeit, `requirements-test.txt` zusätzlich `pypdf` zum Auslesen in Tests und die [Pakete der KI-Anbieter](../ki/modellzugang.md#externe-anbieter-einrichten). Ohne diese Pakete werden die betroffenen Tests lokal übersprungen, in GitHub Actions schlagen sie fehl.

## Architekturentscheidung

**Text bleibt das Original.** Das PDF wird bei jedem Abruf erzeugt und nicht gespeichert. Löschung, Auskunft und Prüfsumme gelten damit weiter an einer Stelle, und frühere Dokumente sind ohne Migration abrufbar.

**Bibliothek.** Geprüft am 24. Dezember 2026: `fpdf2` 2.9.0, Lizenz LGPL-3.0, benötigt Pillow und fontTools. Sie wird unverändert eingebunden. Ausschlaggebend waren der kleine Umfang und das fertige Paket in Ubuntu. Getestet sind 2.7.8 (Ubuntu 24.04) und 2.9.0.

**Schrift.** DejaVu Sans liegt mit Lizenz im Repository, damit das Ergebnis nicht von Schriften des Rechners abhängt. Eingebettet werden nur die verwendeten Zeichen.

## Grenzen

- Die Prüfsumme gilt für den Text, nicht für die PDF-Datei. Eine elektronische Signatur gibt es nicht.
- Kein PDF/A und keine geprüfte Barrierefreiheit.
- Zeichen, die die Schrift nicht enthält, etwa chinesische, erscheinen als leeres Kästchen. Der gespeicherte Text bleibt vollständig.
- Abrufe werden nicht protokolliert. Den Versand beschreibt [Dokumentenversand](dokumentenversand.md).
- Bei vielen gleichzeitigen Abrufen wäre ein eigener Dienst oder ein Zwischenspeicher nötig. Das Ziel dafür ist offen, betroffen wäre nur `pdf.py`.
