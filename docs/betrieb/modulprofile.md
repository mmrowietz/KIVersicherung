# Strukturierte Modulprofile

## Abnahme

- Technische Modulansichten zeigen die zugeordneten Prozesse und deren Schritte aus dem Prozesskatalog.
- Jedes Modul beschreibt seine fachlichen Objekte und deren Eigenschaften.
- Fachliche Einschränkungen werden je Nutzerrolle mit ihrem Stand ausgewiesen.
- Geplante Objektmodelle und Rollenregeln werden als Vorschläge gekennzeichnet. Die Anzeige allein setzt keine Regeln durch.
- Katalog und Prozessverweise werden automatisiert auf Vollständigkeit geprüft.

## Daten und Darstellung

Die technische Modulansicht verwendet `backend/modules/profiles.py` für Objekte, Eigenschaften und fachliche Rollenregeln. `backend/modules/catalog.py` ermittelt die Prozess- und Schrittzuordnung aus dem Prozesskatalog. Dadurch folgen die Verweise Änderungen an den Prozessdefinitionen.

Die Kennzeichnung **Vorschlag** bezeichnet noch nicht umgesetzte Modelle oder fachliche Vorgaben. **Fachlich umgesetzt** bezieht sich auf den lokalen fachlichen Funktionsumfang. Rollenbezogene technische Durchsetzung wird durch diese Beschreibungen nicht bestätigt. Prozessdefinitionen können auch geplante Schritte enthalten.

Die Profile sind Beschreibungen und ersetzen keine fachlichen Tests der jeweiligen Prozesse.
