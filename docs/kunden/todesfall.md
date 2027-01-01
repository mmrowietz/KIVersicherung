# Todesfall

Der Todesfall ist eine [geschlüsselte Änderung](../vertrag/aenderungsschluessel.md). Eine Meldung betrifft eine Person und alle ihre Verträge. Ihre Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md). Den Todesfall erfasst nur der Innendienst. Angehörige können ihn [online melden](#online-meldung). Alle Regeln sind fiktive Demoregeln, rechtliche Vorgaben wurden nicht geprüft.

## Abnahmekriterien

1. Die Meldung speichert Todestag, Angaben zur Meldung und Ansprechpartner. Der Kunde bleibt als Datensatz erhalten.
2. Jeder laufende Vertrag endet mit Ablauf des Todestags, der Beitrag wird taggenau ausgeglichen. Alternativ führt eine andere Person einen Vertrag ab dem Meldetag fort.
3. Mahnungen gegen den verstorbenen Kunden ruhen, sein Mandat wird nicht mehr verwendet und sein Portalzugang ist gesperrt. Andere Kunden desselben Vertrags sind nicht betroffen.
4. Der Ansprechpartner erhält je Vertrag ein Schreiben. Es ist nicht im Kundenportal sichtbar.
5. Eine irrtümliche Meldung ist vollständig rücknehmbar. Danach gelten Vertrag, Beitrag, Mandat, Mahnverfahren und Zugang wie zuvor. Meldung und Rücknahme bleiben gespeichert.
6. Alle Folgen entstehen gemeinsam oder gar nicht. Kein Vertrag verliert seine Kundenzuordnung.

## Online-Meldung

Angehörige melden einen Todesfall öffentlich, ohne Konto. Abnahmekriterien (Gutachten B6):

1. Die Antwort ist für passende und unpassende Angaben gleich. Sie verrät nicht, ob Vertrag oder Person bekannt sind.
2. Passen Vertragsnummer, Nachname und Geburtsdatum zum heutigen Versicherungsnehmer, ruhen seine Mahnungen und Lastschriften sofort, noch vor jeder Prüfung. Verträge, Beiträge und Portalzugang bleiben unverändert.
3. Der Kunde selbst erhält über jede passende Meldung ein Schreiben auf dem bekannten Weg.
4. Die Sterbeurkunde lässt sich hochladen. Sie wird wie jeder Anhang auf Schadsoftware geprüft und ist nur intern sichtbar.
5. Eine Person sieht alle Angaben und die Urkunde. Sie erfasst den Todesfall mit allen bisherigen Möglichkeiten, auch mit Fortführung, oder weist die Meldung mit Begründung zurück.
6. Eine zurückgewiesene Meldung bleibt ohne dauerhafte Folgen: Mahnungen und Lastschriften laufen weiter wie zuvor. Meldung und Ergebnis bleiben gespeichert.
7. Auch Meldungen ohne passenden Vertrag erreichen eine Person.
8. Je Tag nimmt die Regel höchstens eine feste Zahl an Meldungen an.

## Regeln

| Thema | Regel |
| --- | --- |
| Vertragsende | Der Todestag ist der letzte versicherte Tag, frühestens endet der Vertrag zu seinem Beginn. Ein früheres Vertragsende bleibt bestehen, ein späteres wird ersetzt. |
| Fortführung | Es gelten die Prüfungen des [Versicherungsnehmerwechsels](versicherungsnehmerwechsel.md), wirksam ab dem Meldetag. Bis dahin läuft der Vertrag weiter und der Beitrag gehört zum Konto des Verstorbenen. Je Meldung kann ein Vertrag fortgeführt werden, die übrigen enden. |
| Abgelehnte Fortführung | Die Ablehnung wird gespeichert, die Todesfallmeldung nicht. Sie ist danach ohne Fortführung oder mit einer anderen Person zu erfassen. |
| Bereits beendete oder übertragene Verträge | Nur Mahnungen, Mandat und Portalzugang sind betroffen. |
| Künftiger Wechsel auf den Verstorbenen | Er ist vor der Meldung zurückzunehmen. |
| Sperre weiterer Vorgänge | Solange die Meldung gilt, sind Vertragsänderungen, Kündigungen, Zahlweise, Mandate, Kundenänderungen, Zusammenführungen und neue Policen für diesen Kunden gesperrt. Zahlungen und Auszahlungen bleiben möglich, ebenso der fristgerechte Widerruf des Antrags. |
| Rücknahme | Ein ersetztes Vertragsende gilt wieder. Eine Fortführung wird samt aller danach erfassten Vorgänge der neuen Versicherungsnehmer zurückgenommen. Deren Zahlungen bleiben als Guthaben auf ihrem Konto. Ein inzwischen widerrufener Antrag bleibt widerrufen. |
| Zahlungsfrist | Der nach einer Rücknahme erneut berechnete Beitrag erhält eine neue Zahlungsfrist. Ein durch die Gutschrift ausgeglichenes Mahnverfahren bleibt beendet. |
| Korrektur | Ein falscher Todestag oder Ansprechpartner wird durch Rücknahme und neue Meldung berichtigt. |

## Daten

| Tabelle | Inhalt |
| --- | --- |
| `change_cases` | Meldung mit Schlüssel `policyholder_death`, Todestag, Ansprechpartner und Bearbeitung. Die Rücknahme ist ein eigener Vorgang mit `policyholder_death_retraction`. |
| `change_effects` | Ergebnis je Vertrag (beendet, übertragen oder schon beendet, samt ersetztem Vertragsende), ruhende Mahnungen, ruhendes Mandat und Portalsperre |
| `policy_change_withdrawals` | Zurückgenommene Vertragsänderungen |
| `online_death_reports`, `online_death_report_files`, `online_death_report_results` | Online-Meldung mit Ansprechpartner, Urkunde und Ergebnis der Prüfung |

Maßnahmen gelten, solange ihre Meldung nicht zurückgenommen ist. Deshalb entsteht bei der Rücknahme kein zweiter Zustand, der abweichen könnte.

## Schnittstellen

Öffentlich, ohne Konto:

- `POST /api/public/death-reports`: `contract_number`, `last_name`, `birth_date`, `date_of_death`, `relation`, `contact`
- `POST /api/public/death-reports/{reference}/certificate`: Datei als Rohdaten mit Kopfzeile `X-File-Name`

Im internen Bereich:

- `GET /api/internal/death-reports`, `GET /api/internal/death-reports/{id}/certificate`, `POST /api/internal/death-reports/{id}/dismiss` (`reason`)

- `GET /api/internal/customers/{id}/death`: Meldungen und fortführbare Verträge
- `POST /api/internal/customers/{id}/death`: `date_of_death`, `evidence`, `contact` und optional `continuation` mit `policy_id`, `family`, `children`, `birth_date` sowie `customer_id` oder `customer`
- `POST /api/internal/customers/{id}/death/retract`: `reason`

## Architekturentscheidung

Die Portalsperre steht im Vertragsbestand und nicht in der getrennten Kontendatenbank. So entsteht sie in derselben Transaktion wie die übrigen Folgen und gilt auch für später angelegte Konten. Die API prüft sie bei jeder Anfrage aus dem Kundenbereich und bei der Anmeldung. Weitere Rollen desselben Kontos bleiben nutzbar.

Eine Fortführung wird über eine eigene Rücknahme der Vertragsänderung aufgehoben und nicht durch einen zweiten Wechsel. Ein zweiter Wechsel würde den Beitrag mit dem heutigen Alter neu berechnen.

## Grenzen

- Es gibt keine Erben als Vertragspartner. Rechnungen und Gutschriften bleiben auf den Namen des Verstorbenen ausgestellt, der Ansprechpartner erhält den Kontostand im Schreiben.
- Guthaben werden nach einer Meldung nicht [automatisch ausgezahlt](../zahlung/zahlungsverkehr.md#guthaben).
- Ein ruhendes Mahnverfahren lässt sich nur durch Rücknahme der Meldung fortsetzen.
- Ein bereits beendeter Vertrag wird nachträglich fortgeführt, indem die Meldung zurückgenommen und mit Fortführung neu erfasst wird. Die Fortführung beginnt dann am neuen Meldetag.
- Nachweise bei der internen Erfassung werden nicht als Datei gespeichert, nur die Urkunde einer Online-Meldung.
- Meldungen, die zu keinem Vertrag passen, gehören zu keinem Kunden. Auskunft und Löschlauf erfassen sie nicht, eine eigene Löschfrist fehlt.
- Ein Lastschriftlauf gibt es nicht. Ein künftiger muss offene passende Meldungen berücksichtigen (`death_intake.held_since`).
- Erben werden nicht nachgewiesen. Das Erbrecht fehlt noch in der Rechtsdatenbank.
