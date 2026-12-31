# Policenverwaltung

## Umfang und Abnahme

Die lokale Demo bietet eine gemeinsame Policenverwaltung mit einer Versicherer- und einer Kundenperspektive. Die Kundenperspektive verwendet eine ausdrücklich ausgewählte Demo-Kunden-ID. Im Kundenportal bestimmt das angemeldete Konto den Kunden. Ein produktives Kundenportal ist noch nicht umgesetzt.

- Die Versichereransicht zeigt alle Policen und deren fachlichen Stand.
- Die Kundenansicht zeigt die Policen des ausgewählten Kunden.
- Beide Ansichten zeigen Produktversion, Beitrag, Laufzeit und Status sowie historische Stände.
- Storno, Familienänderung und Umzug nutzen die bestehenden produktbezogenen Prüfungen und Historien. Der Umzug wird über die Kundenversion erfasst.
- Die bestehenden Ansichten für Neuanträge bleiben erhalten.

Für den produktiven Einsatz sind Identitätsprüfung, Rollen und Berechtigungen, Freigabeprozesse, Zustellung von Erklärungen und die fachliche Festlegung zulässiger Selbstbedienungsaktionen offen. Die Demo erzeugt keine rechtsverbindlichen Erklärungen.

## Bedienung

Backend mit `python3 -m backend` starten und in der Navigation **Policenverwaltung** öffnen. Unter **Versicherer** erscheint der gesamte Bestand. Unter **Kunde** wird ein Demo-Kunde ausgewählt. Der Stand zum gewählten Datum berücksichtigt geplante, aktive, stornierte, widerrufene und beendete Verträge. Historien und Preisentscheidungen können je Police geöffnet werden.

Familienänderungen und Stornos nutzen die vorhandenen Produktregeln. Eine Anschriftsänderung wird am Kunden erfasst und für dessen betroffene Verträge berücksichtigt. Die verfügbaren Aktionen sind in beiden Demo-Perspektiven gleich. Eine produktive Selbstbedienung benötigt eine fachliche Entscheidung über Freigaben und zulässige Aktionen.

## Schnittstellen

- `GET /api/internal/policies` liefert die Übersicht. Optional sind `customer_id` und `effective_at` als Queryparameter.
- `GET /api/internal/policies/{id}/at` liefert den Stand mit optionalem `known_at`.
- `GET /api/internal/policies/{id}/history` und `GET /api/internal/policies/{id}/changes` liefern Historie und Preisentscheidungen.
- `POST /api/internal/policies/{id}/changes`, `POST /api/internal/policies/{id}/cancel` und `POST /api/internal/customers/{id}/changes` verwenden die bestehenden Änderungsprozesse.
- `GET` und `POST /api/{internal|customer}/policies/{id}/tariff` vergleichen und wechseln den Tarif, siehe [Tarifwechsel](tarifwechsel.md).
- `POST /api/{internal|customer}/policies/{id}/special-cancellation` kündigt nach einer [Beitragserhöhung](beitragsanpassung.md) zum Anpassungstag.
- `POST /api/{internal|customer}/policies/{id}/claim-cancellation` kündigt [nach einem Schaden](../kunden/kundenkuendigung.md), `…/withdraw-cancellation` nimmt eine Kündigung zurück.

Die Übersicht zeigt Kundennamen aus dem aktuellen Kenntnisstand. Die zeitliche Auswahl bezieht sich auf den Vertragsstand. Für sehr große Bestände sind serverseitige Seitennavigation und eine separate, messbar optimierte Leseprojektion vorgesehen.

Stornogründe werden aus dem Produktkatalog ausgewählt. Siehe [Beendigungsgründe](beendigungsgruende.md).

## Rechnungen und Dokumente

Bei der Policierung entstehen in derselben Transaktion die Erstrechnung, ein Versicherungsschein und ein Rechnungsdokument. Ein wirksamer Antragswiderruf erzeugt eine Gutschrift. Vertragsänderung, Kündigung und deren Rücknahme erzeugen Dokumente und bei Beitragsunterschied eine Nachbelastung oder Gutschrift, siehe [Abrechnung bei Vertragsänderungen](aenderungsabrechnung.md). Abruf über `GET /api/{internal|customer}/policies/{id}/invoices` und `.../documents`. Dokumente sind unveränderliche Texte mit Prüfsumme.

Folgejahre berechnet der [Tageslauf](../betrieb/tageslauf.md). Er verlängert auch befristete Verträge, siehe [Vertragsverlängerung](vertragsverlaengerung.md). Die Übersicht zeigt, ob sich ein Vertrag zum Ende verlängert.

Zahlungseingänge, Auszahlungen und offene Posten beschreibt [Zahlungen](../zahlung/zahlungen.md), überfällige Beträge die [Mahnung](../zahlung/mahnung.md). Kündigungsvorschläge und die Kündigung durch den Versicherer stehen in [Versichererkündigung](versichererkuendigung.md).

Rechnungen weisen die [Versicherungsteuer](../recht/versicherungsteuer.md) aus. Alle Dokumente sind [als PDF](../betrieb/dokumente-pdf.md) abrufbar und werden [zugestellt](../betrieb/dokumentenversand.md), der Postversand ist simuliert. Vor der Erweiterung erstellte Policen haben keine Rechnung.
