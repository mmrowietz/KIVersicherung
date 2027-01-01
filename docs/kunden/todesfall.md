# Todesfall

Der Todesfall ist eine [geschlüsselte Änderung](../vertrag/aenderungsschluessel.md). Eine Meldung betrifft eine Person und alle ihre Verträge. Ihre Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md). Die Erfassung ist nur intern möglich. Alle Regeln sind fiktive Demoregeln, rechtliche Vorgaben wurden nicht geprüft.

## Abnahmekriterien

1. Die Meldung speichert Todestag, Angaben zur Meldung und Ansprechpartner. Der Kunde bleibt als Datensatz erhalten.
2. Jeder laufende Vertrag endet mit Ablauf des Todestags, der Beitrag wird taggenau ausgeglichen. Alternativ führt eine andere Person einen Vertrag ab dem Meldetag fort.
3. Mahnungen gegen den verstorbenen Kunden ruhen, sein Mandat wird nicht mehr verwendet und sein Portalzugang ist gesperrt. Andere Kunden desselben Vertrags sind nicht betroffen.
4. Der Ansprechpartner erhält je Vertrag ein Schreiben. Es ist nicht im Kundenportal sichtbar.
5. Eine irrtümliche Meldung ist vollständig rücknehmbar. Danach gelten Vertrag, Beitrag, Mandat, Mahnverfahren und Zugang wie zuvor. Meldung und Rücknahme bleiben gespeichert.
6. Alle Folgen entstehen gemeinsam oder gar nicht. Kein Vertrag verliert seine Kundenzuordnung.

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

Maßnahmen gelten, solange ihre Meldung nicht zurückgenommen ist. Deshalb entsteht bei der Rücknahme kein zweiter Zustand, der abweichen könnte.

## Schnittstellen

Nur im internen Bereich:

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
- Nachweise werden nicht als Datei gespeichert.
