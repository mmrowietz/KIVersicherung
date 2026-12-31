# Änderungsplanung

Hier stehen die Regeln, nach denen Ideen, Schritte und Entscheidungen geführt werden. Den Stand selbst zeigt der **[Projektstand](projektstand.md)**, in der Webapp unter **Technischer Arbeitsplatz → Projektstand**.

## Eine Quelle

Alle Angaben zum Stand stehen in `backend/project_status/stand.toml`. Daraus entstehen die Seite der Webapp und `docs/projektstand.md`. Pläne beschreiben Inhalt, Gründe und Abnahme eines Schritts. Ob er fertig ist, steht nur in der Statusdatei.

| Abschnitt | Nummer | Inhalt |
| --- | --- | --- |
| `entries` | `AP-n` | Idee oder Vorgabe mit Quelle. Mit Schritten folgt der Stand aus diesen, sonst steht er dort: `demand` (bei Bedarf), `operation` (vor einem echten Betrieb nötig), `postponed`, `done` oder `rejected` |
| `steps` | Zahl | Arbeitspaket mit Voraussetzungen und Entscheidungen. Zustände: `proposed`, `approved`, `partly` (mit offenem Rest), `done`, `postponed` |
| `decisions` | `En` | Frage mit Antwort. Bei `open` steht dort der Vorschlag. `legal` heißt: Eine Zwischenregel gilt, bis die Rechtsprüfung vorliegt |
| `todos` | – | Aufgaben, die nur du in der App erledigen kannst |

Nummern werden nie neu vergeben. Verworfenes bleibt mit Grund stehen.

## Ablauf

1. Eine neue Idee kommt als eine Zeile in `entries`.
2. Einen ausführlichen Plan mit Abnahmekriterien gibt es erst, wenn der Schritt an der Reihe ist.
3. Umgesetzt wird ein Schritt erst nach deiner Freigabe.
4. Kleine Entscheidungen kommen gesammelt in einen Pull Request.
5. Nach jeder Änderung `python3 -m backend.project_status --write` ausführen. Ohne `--write` prüft der Befehl nur.

## Prüfungen

`tests/test_projektstand.py` schlägt in diesen Fällen fehl:

- Eine Nummer ist doppelt, unbekannt oder verweist im Kreis.
- Ein Schritt ist fertig, obwohl seine Voraussetzung nicht begonnen oder eine Entscheidung offen ist.
- `docs/projektstand.md` ist veraltet oder ein verlinktes Dokument fehlt.
- Ein Plan nennt eine Entscheidung offen, die getroffen ist, oder umgekehrt.

Ob ein Schritt wirklich fertig ist, kann der Test nicht erkennen.

## Projektstand in der Webapp

Umgesetzt am 30. Dezember 2026 als Schritt 67. **Abnahme:**

- Die Seite zeigt zuerst, was auf dich wartet, dann mögliche, blockierte und vorgeschlagene Schritte. Fertiges ist eingeklappt.
- Jeder blockierte Schritt nennt, worauf er wartet. Jede offene Entscheidung nennt die Schritte, die sie aufhält.
- Die Seite ist nur lesend und braucht die Rolle `technical`.

**Übergangslösung:** Die Datei im Repository genügt, solange eine Person mit Agenten arbeitet. Zielsystem ist ein Aufgabensystem wie GitHub Issues. Auslöser ist ein Team, das den Stand gleichzeitig ändert. Schnittstelle ist `project_status.overview()`, übernommen werden alle Einträge mit ihren Nummern. Abnahme: gleiche Zahl je Zustand vor und nach dem Wechsel.
