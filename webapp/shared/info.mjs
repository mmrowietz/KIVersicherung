/** Hinweise hinter dem „i“. Alle Texte stehen hier, Seiten nennen nur den Schlüssel. Siehe docs/betrieb/hinweistexte.md.
 *  Pflichtangaben gehören sichtbar auf die Seite. Das „i“ erklärt nur zusätzlich. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

/** Je Begriff ein Titel und ein oder mehrere Absätze. */
export const TERMS = {
  'account.frequency': ['Zahlweise', 'Sie zahlen den Jahresbeitrag in einer Summe oder in Raten. Eine Änderung gilt ab dem nächsten Zeitraum, für den noch keine Rechnung besteht.'],
  'account.history': ['Stand zu einem Datum', 'Sie sehen, welche Angaben an diesem Tag galten. Spätere Änderungen sind dann ausgeblendet.'],
  'account.tariff': ['Tarif wechseln', 'Ein Wechsel ändert Leistungen und Beitrag Ihres Vertrags. Vor dem Wechsel sehen Sie den neuen Beitrag.'],
  'case.preparation': ['Aufbereitung', 'Feste Regeln stellen zusammen, was zu diesem Fall gespeichert ist, und schlagen passende Begründungen vor. Die Entscheidung trifft eine Person.', 'Ändert sich der Fall vor dem Speichern, ist eine neue Durchsicht nötig.'],
  'claim.advance': ['Abschlag', 'Dauert die Prüfung nach der Meldung länger als einen Monat, kann der Kunde den Betrag verlangen, der voraussichtlich mindestens zu zahlen ist (§ 14 Abs. 2 VVG).', 'Der Abschlag wird auf die spätere Leistung angerechnet.'],
  'claim.analysis': ['Auswertung mit KI', 'Ein selbst betriebenes Modell liest Angaben aus und schätzt ein, ob der Tarif den Teilschaden deckt. Jeder Vorschlag nennt seine Textstelle.', 'Vorerst nur für erfundene Schäden und nie bei Angaben zur Gesundheit. Prüfen Sie jeden Vorschlag am Text, die Entscheidung treffen Sie.'],
  'claim.assignment': ['Vertragszuordnung', 'Vertrag und Schadentag bestimmen, welcher Tarif gilt und ob Schutz bestand. Eine Änderung prüft alle Teilschäden neu. Die frühere Zuordnung bleibt gespeichert.'],
  'claim.decision': ['Prüfung und Entscheidung', 'Wer den Schaden in Prüfung nimmt, entscheidet auch. Der Kunde erhält zu jeder Entscheidung ein Schreiben mit der Begründung.', 'Eine Ablehnung oder Kürzung trifft eine Person, keine Regel.'],
  'claim.recourse': ['Rückgriff bei Dritten', 'Haftet ein Dritter mit, gehen die Ansprüche des Kunden nach unserer Zahlung auf den Versicherer über (§ 86 VVG).', 'Haushalt und Mitversicherte sind ausgeschlossen. Der Kunde sieht nur, was er selbst gemeldet hat.'],
  'claim.small_claim': ['Regel für kleine Schäden', 'Eine feste Regel prüft Sachschäden mit bestätigter und belegter Forderung bis 500 €. Sie sagt voll zu oder gibt den Fall mit Gründen an eine Person.', 'Sie lehnt nie ab und kürzt nie. Bis zur Freigabe durch die Geschäftsleitung rechnet sie nur mit.'],
  'claim.items': ['Teilschäden', 'Ein Ereignis kann mehrere Schäden verursachen, etwa an einer Vase und an einem Teppich. Jeder Teilschaden wird einzeln geprüft und entschieden.'],
  'claim.payment': ['Zahlungen', 'Eine zweite Person gibt die Auszahlung frei. Sie darf weder über den Schaden entschieden noch die Zahlung vorgeschlagen haben.', 'Nur Zusagen der Regel für kleine Schäden brauchen keine Freigabe.'],
  'claim.report': ['Schaden melden', 'Melden Sie einen Schaden möglichst bald. Geben Sie an, was Sie wissen. Weitere Angaben und Dateien können Sie später ergänzen.', '„Versichert“ heißt, dass am Schadentag Schutz bestand. Über die Leistung entscheiden wir danach.'],
  'claim.reserve': ['Reserve', 'Die Reserve ist der Betrag, den der Versicherer für diesen Schaden zurücklegt. Sie ist geschätzt und keine Zusage an den Kunden.'],
  'dispute.file': ['Einspruch', 'Mit einem Einspruch prüft eine Person die Entscheidung neu, die daran nicht beteiligt war. Er kostet nichts und braucht keine besondere Form.', 'Eine Klage oder eine Beschwerde bei der Aufsicht bleibt daneben möglich.'],
  'mailbox.triage': ['Einordnung', 'Eine feste Regel sucht beim Eingang nach möglichen Kündigungen, Widerrufen, Einsprüchen, Gerichtssachen und Beschwerden. Eine KI kann Hinweise ergänzen, aber keinen entfernen.', 'Ihre Einordnung zählt. Vorerst liest die KI nur erfundene Nachrichten und nie Angaben zur Gesundheit.'],
  'proceeding.letter': ['Schreiben', 'Eine feste Regel hebt jedes Datum, jede Dauer und jede Erwähnung einer Frist hervor und schlägt den letzten Tag vor. Sie berücksichtigt keine Feiertage und rechnet eher zu früh.', 'Prüfen Sie jeden Tag am Original. Eine zweite Person bestätigt jede Frist.'],
  'policy.holder': ['Versicherungsnehmer wechseln', 'Der Vertrag geht ab dem gewählten Tag auf eine andere Person über. Ältere Rechnungen und Schäden bleiben beim bisherigen Versicherungsnehmer.'],
  'policy.deferral': ['Zahlungsaufschub', 'Sie können bitten, offene Beiträge später zu zahlen. Bis 30 Tage sagt eine Regel einmal in zwölf Monaten zu, wenn kein Verfahren zur Kündigung läuft. Alles andere entscheidet eine Person. Die Beiträge bleiben geschuldet.'],
  'policy.hold': ['Mahnsperre', 'Solange die Sperre gilt, verschickt die App keine Mahnung. Der offene Betrag bleibt geschuldet.'],
  'policy.insurer_termination': ['Kündigung durch den Versicherer', 'Die App schlägt eine Kündigung nur vor, wenn die gesetzlichen Voraussetzungen erfüllt sind. Eine Person entscheidet.', 'Ist der erste Beitrag offen, ist nur der Rücktritt vom Vertrag möglich (§ 37 VVG).'],
  'policy.termination': ['Kündigen', 'Eine Kündigung beendet den Vertrag zu einem späteren Tag. Ein Widerruf hebt ihn dagegen von Anfang an auf und ist nur in der Widerrufsfrist möglich.'],
  'policy.withdrawal': ['Widerrufen', 'Sie können den Vertrag innerhalb der Widerrufsfrist ohne Begründung widerrufen. Wir prüfen die Frist automatisch und bestätigen den Eingang sofort.'],
  'policy.disclosure': ['Fragen zu Ihren Angaben', 'Passt eine Angabe im Vertrag nicht zu dem, was wir wissen, fragen wir Sie zuerst. Danach entscheidet eine Person.'],
  'policy.transfer': ['Übertragen', 'Sie laden eine andere Person mit einem Code ein. Erst nach ihrer Zustimmung und der Widerrufsfrist geht der Vertrag über.'],
  'profile.transfer': ['Vertrag übernehmen', 'Wurden Sie eingeladen, geben Sie hier Vertragsnummer und Code ein.'],
  'bank.statement': ['Kontoauszug', 'Dieselbe Datei und derselbe Umsatz zählen nur einmal. Passt eine Angabe nicht, wird die Datei als Ganzes abgelehnt.'],
  'bank.sanctions': ['Sanktionsprüfung', 'Vor jeder Zahlung vergleicht eine Regel den Namen mit der Liste. Ein Treffer hält alle Zahlungen an diese Person an, bis die Rolle legal ihn klärt.', 'Bitte dem Kunden keinen Treffer mitteilen, bevor legal das freigibt.'],
  'policy.credit': ['Guthaben', 'Ein Guthaben zahlen wir aus, sobald der Vertrag beendet ist oder sich 30 Tage lang nichts auf dem Konto bewegt. Nach einem Wechsel des Kontos warten wir sieben Tage.'],
  'profile.birth_date': ['Geburtsdatum', 'Das Alter bestimmt Ihren Beitrag. Vor dem Speichern sehen Sie, was sich ändert. Ändert sich ein Beitrag, brauchen wir einen Nachweis und Ihre Zustimmung.'],
  'profile.privacy': ['Auskunft und Löschung', 'Sie können jederzeit erfahren, was wir über Sie gespeichert haben, und die Löschung verlangen. Beides kostet nichts und braucht keine Begründung.', 'Vorher fragen wir nach einem Code, damit niemand sonst an Ihre Daten kommt.'],
  'profile.mail': ['Hinweise per E-Mail', 'Die E-Mail sagt nur, dass neue Post im Portal liegt. Sie enthält keine Einzelheiten zu Ihrem Vertrag.'],
  'profile.measurement': ['Messung der Bedienung', 'Wir messen nur, ob eine Stelle der Seite benutzt wird, und nur solange ein Vergleich läuft. Ein Widerspruch hat keine Nachteile.'],
  'profile.contract': ['Weiteren Vertrag zuordnen', 'Der Code steht in dem Schreiben, das wir zu diesem Vertrag geschickt haben. So gelangt kein fremder Vertrag in Ihr Konto.'],
};

/** Erklärung neben dem Seitentitel, je Bereich und Seite. */
export const PAGES = {
  'public/produkte': ['Produkte', 'Eine Sparte enthält Produkte, ein Produkt mehrere Tarife. Zu jedem Tarif sehen Sie Leistungen, Grenzen und Bedingungen.'],
  'public/antrag': ['Antrag', 'Sie berechnen zuerst den Beitrag, lesen die Unterlagen und stellen dann den Antrag. Regeln prüfen ihn sofort.', 'Haben Sie schon eine Antragsnummer und einen Code, wählen Sie „Antrag bestätigen“.'],
  'public/nachweis': ['Antrag bestätigen', 'Mit dem Code aus unserem Schreiben weisen Sie nach, dass der Antrag von Ihnen stammt.'],
  'public/angebot': ['Angebot', 'Der gespeicherte Beitrag gilt bis zum angegebenen Tag. Danach berechnen Sie ihn neu.'],
  'public/widerruf': ['Widerruf', 'Sie brauchen dafür kein Konto und müssen keinen Grund nennen. Sie erhalten sofort eine Eingangsbestätigung.'],
  'public/todesfall': ['Todesfall melden', 'Sie brauchen dafür kein Konto. Passen die Angaben zu einem Vertrag, ruhen Mahnungen sofort. Eine Person prüft die Sterbeurkunde.'],
  'public/uebernahme': ['Vertrag übernehmen', 'Vor Ihrer Zustimmung sehen Sie alle Unterlagen und Ihren Beitrag. Bis zum Wechsel können Sie zurücktreten.'],
  'public/zugang': ['Zugang', 'Den Code erhalten Sie mit einem Schreiben zu Ihrem Vertrag. Damit legen Sie Ihr Konto für das Kundenportal an.'],
  'customer/policies': ['Meine Policen', 'Hier ändern Sie Angaben zum Vertrag, sehen Rechnungen und Dokumente und können kündigen oder widerrufen.'],
  'customer/claims': ['Meine Schäden', 'Melden Sie hier einen Schaden, den Sie anderen zugefügt haben, und verfolgen Sie, wie weit die Prüfung ist.'],
  'customer/disputes': ['Einsprüche', 'Hier widersprechen Sie einer Entscheidung oder beschweren sich. Eine Person, die nicht beteiligt war, antwortet Ihnen.'],
  'customer/mailbox': ['Postfach', 'Hier stehen Ihre Nachrichten an uns und unsere Antworten. Auch Dateien können Sie hier senden.'],
  'customer/profile': ['Meine Daten', 'Hier ändern Sie Ihre Kontaktdaten, rufen Ihre gespeicherten Daten ab und legen fest, wie wir Sie informieren und wie wir Schäden bearbeiten dürfen.'],
  'internal/overview': ['Übersicht', 'Jede Kachel öffnet einen Arbeitsbereich. Fast alles läuft nach Regeln, hier greifen Sie nur bei Bedarf ein.'],
  'internal/applications': ['Neuanträge', 'Regeln entscheiden über Anträge ohne Mitarbeitende. Hier erfassen Sie Anträge für Kunden und klären offene Fälle.'],
  'internal/policies': ['Policenverwaltung', 'Jede Änderung wird mit dem Tag gespeichert, ab dem sie gilt. Frühere Stände bleiben abrufbar.', 'Mit „Perspektive“ sehen Sie den Vertrag so wie der Kunde.'],
  'internal/claims': ['Schäden', 'Eine Person entscheidet je Teilschaden, eine zweite gibt die Auszahlung frei. Eindeutige kleine Sachschäden kann eine freigegebene Regel voll zusagen.'],
  'internal/disputes': ['Einsprüche', 'Zuständig ist immer eine Person, die an der Entscheidung nicht beteiligt war. Die Liste ist nach Frist sortiert.'],
  'internal/bank': ['Zahlungsverkehr', 'Eindeutige Umsätze bucht eine Regel. Hier steht nur, was eine Person klären muss.', 'Solange ein Eingang unklar ist, wird kein möglicher Zahler gemahnt.'],
  'internal/recoveries': ['Forderungen', 'Aus offenen Beiträgen und Rückforderungen werden hier Klagen oder Mahnbescheide. Eine zweite Person gibt jeden Vorschlag frei.'],
  'internal/mailbox': ['Postfach', 'Antworten sind bis zum Ende des dritten Werktags vorgesehen. Die App bestimmt nach Regeln, wer zuständig ist.'],
  'internal/premium-adjustments': ['Beitragsanpassung', 'Die Vorschau zeigt die Wirkung auf den Bestand. Erst wenn zwei Personen der Geschäftsleitung zugestimmt haben, setzt der Tageslauf neue Beiträge um.'],
  'internal/deliveries': ['Versand', 'Der Tageslauf stellt Schreiben im Portal oder per Post zu. Nach drei gescheiterten Versuchen klärt eine Person den Fall.'],
  'internal/event-reviews': ['Prüfliste', 'Hier landen Vertragsereignisse, die eine Regel nicht eindeutig auswerten konnte.'],
  'internal/death-reports': ['Sterbemeldungen', 'Hier prüfen Sie online gemeldete Todesfälle. Verträge enden erst, wenn Sie den Todesfall erfassen.'],
  'internal/transfers': ['Übertragungen', 'Hier liegen Vertragsübertragungen, die eine Regel nicht selbst entschieden hat.'],
  'internal/worklist': ['Arbeitskorb', 'Jeder Fall, den eine Person entscheiden muss, mit seiner Frist. Er verschwindet, sobald der Grund entfällt. Entschieden wird auf der Seite des Falls.'],
  'internal/oversight': ['Automatische Abläufe', 'Jeder Ablauf, der ohne Menschen arbeitet, steht hier mit Regel, Zuständigen und Kennzahlen. Angehaltene Abläufe entscheiden nichts, ihre Fälle bleiben gespeichert.', 'Zuständige benennt die Geschäftsleitung. Anhalten, fortsetzen und neue Regeln freigeben dürfen auch die Zuständigen selbst.'],
  'internal/reports': ['Quartalsberichte', 'Nach jedem Quartal entsteht ein Entwurf mit den Kennzahlen des Bestands. Er zeigt nur Summen und Anzahlen, keine Angaben zu Kunden.', 'Freigeben oder zurückgeben kann ihn nur die Geschäftsleitung. Spätere Buchungen ändern eine Fassung nicht, sie erscheinen erst in einer neuen.'],
  'internal/governance': ['Leitung und Beschlüsse', 'Wesentliche Entscheidungen gelten erst, wenn zwei Personen der Geschäftsleitung zustimmen. Hier stehen auch die fünf Schlüsselfunktionen.', 'Die Revision braucht ein Konto, das nur lesen darf. Wer den Datenschutz verantwortet, darf nicht zugleich leiten oder die Technik verwalten.'],
  'internal/incidents': ['Vorfälle', 'Melden Sie Störungen, Angriffe und Datenpannen sofort, auch bei Verdacht. Die Fristen laufen ab dem Zeitpunkt, an dem der Vorfall bekannt wurde.', 'Die App berechnet Fristen und schreibt Entwürfe. An Behörden sendet sie nichts.'],
  'internal/it-operations': ['IT-Betrieb', 'Die App sichert jeden Tag alle Daten und stellt jede Woche eine Sicherung zur Probe wieder her. Das Verzeichnis der Systeme entsteht aus dem Programm.', 'Eine Person stuft Dienstleister ein und legt den Notfallplan vor. Die Geschäftsleitung beschließt ihn jedes Jahr neu.'],
  'internal/injuries': ['Große Schäden', 'Über Personenschäden entscheidet immer eine Person. Gesundheitsdaten liegen in einer getrennten Akte, jeder Zugriff wird gespeichert.', 'Über 50.000 Euro je Schaden stimmen vorher zwei Personen der Geschäftsleitung zu. Renten zahlt die App nach der Freigabe zum fälligen Tag.'],
  'internal/recourse': ['Rückgriff', 'Nach jeder Zahlung prüft eine Regel, ob ein Dritter mithaftet. Geklärte Beträge fordert sie nach der Freigabe selbst von Unternehmen und Versicherern.', 'Gegen Privatpersonen entscheidet die Rolle „legal“. Wer mit dem Kunden zusammenlebt oder mitversichert ist, muss nie zahlen.'],
  'internal/disclosure-cases': ['Falsche Angaben und Gefahrerhöhung', 'Die App berechnet Fristen und Beiträge, hört den Kunden an und schreibt die Briefe. Eine Person bewertet das Verschulden und wählt die Folge.', 'Die Frist beginnt mit dem Tag, an dem das Unternehmen von der falschen Angabe erfuhr. Nach ihrem Ablauf bleibt der Vertrag unverändert.'],
  'internal/product-approval': ['Produktfreigabe', 'Ein Tarif wird nur mit gültiger Freigabe verkauft. Ändert sich sein Inhalt, braucht er eine neue.', 'Die Versicherungsmathematik nimmt Stellung, zwei Personen der Geschäftsleitung geben frei. Kennzahlen berechnet die App jeden Monat.'],
  'internal/data-protection': ['Datenschutz-Nachweise', 'Verzeichnis und Löschplan entstehen aus den Katalogen der App. Die Folgenabschätzung ergänzen Personen.', 'Den Rat gibt die bestellte Person für den Datenschutz, zwei Personen der Geschäftsleitung bestätigen.'],
  'internal/decision-reasons': ['Begründungen', 'Wer über einen Schaden oder eine Kündigung entscheidet, wählt die Begründung aus diesem Katalog. Die Rolle legal gibt neue Texte frei.', 'Passt keine Begründung, schreibt die Person einen Freitext. Er erscheint hier als Lücke.'],
  'internal/market-products': ['Marktprodukte', 'Der Katalog enthält öffentliche Angaben anderer Versicherer mit Quelle und Abrufdatum. Eigene Tarife sind davon getrennt.'],
  'internal/market': ['Marktvergleich', 'Verglichen werden nur Angaben mit freigegebener Quelle. Eine leere Stelle heißt „nicht bekannt“, nicht „nicht versichert“.'],
  'internal/market-landscape': ['Privathaftpflicht im Überblick', 'Die Übersicht zeigt, zu welchen Anbietern Tarife und Leistungen schon erfasst sind.'],
  'internal/product-development': ['Produktentwicklung', 'Alle Auswertungen rechnen mit erzeugten Schäden, nicht mit Daten von Kunden.'],
  'internal/experiments': ['Experimente', 'Ein Experiment vergleicht zwei Darstellungen im Portal. Es startet erst, wenn die Rolle legal es freigegeben hat.'],
  'internal/legal': ['Rechtsdatenbank', 'Gesetze und Urteile stehen im amtlichen Wortlaut. Interpretationen und Gutachten sind Vorschläge, bis die Rolle legal sie freigibt.'],
  'internal/work-customers': ['Kundenverwaltung', 'Kunden ändern ihre Daten meist selbst im Portal. Hier erfassen Sie Änderungen für sie und bearbeiten Todesfälle und Datenschutz.'],
  'internal/work-products': ['Produktverwaltung', 'Tarife liegen als unveränderliche Versionen vor. Bestehende Verträge behalten ihre Version.'],
  'internal/work-law-compliance-reporting': ['Compliance', 'Hier prüfen Sie einen Sachverhalt gegen hinterlegte Vorgaben. Das Ergebnis ersetzt keine Rechtsberatung.'],
  'technical/modules': ['Modulkatalog', 'Ein Modul ist ein fachlich abgegrenzter Teil der Anwendung. Die Beschreibung umfasst auch geplante Funktionen.'],
  'technical/product-catalog': ['Sparten und Produkte', 'Hier sehen Sie auch Produktversionen, die nicht mehr verkauft werden.'],
  'technical/architecture': ['Datenarchitektur', 'Die Darstellung zeigt, welche Datenbestände es gibt und wie sie zusammenhängen.'],
  'technical/database': ['Datenbank-Explorer', 'Der Explorer liest nur. Angaben zu Personen können sichtbar sein, nutzen Sie ihn deshalb nur bei Bedarf.'],
  'technical/processes': ['Prozesswege', 'Jeder Prozess zeigt seine Schritte und die Daten, die er liest oder schreibt. Geplante Schritte sind gekennzeichnet.'],
  'technical/events': ['Vorgangskatalog', 'Ein Vorgang ist etwas, das einen Zustand ändert, etwa eine Kündigung. Der Katalog nennt Voraussetzungen, Folgen und Auslöser.'],
  'technical/automation': ['Automatisierung', 'Regeln werten Vertragsereignisse aus. Jede Entscheidung nennt die Version der Regel.'],
  'technical/project-status': ['Projektstand', 'Die Seite zeigt den Stand des Projekts und nicht den Betrieb der Versicherung. Sie kommt aus einer Datei im Repository und lässt sich hier nicht ändern.'],
  'technical/ai-models': ['KI-Modelle', 'Beide Schalter sind anfangs aus. Ausgeschaltet geht keine Anfrage hinaus, eine schon laufende endet noch. Eine Anwendung arbeitet nur mit einem Modell, das für sie gemessen, von der zuständigen Rolle freigegeben und ihr zugeordnet ist. Kundendaten gehen auch eingeschaltet an keinen externen Anbieter.'],
  'technical/staff-tasks': ['Mitarbeiterbeteiligung', 'Die Übersicht zeigt, wo Personen eingreifen und ob ein Gesetz das verlangt.'],
  'admin/accounts': ['Konten', 'Rollen bestimmen, welche Bereiche ein Konto sieht. Ein Konto wird gesperrt, nicht gelöscht.'],
  'admin/erasure': ['Löschläufe', 'Die Vorschau nennt die Daten, deren Aufbewahrungsfrist vorbei ist. Nach der Freigabe lassen sie sich nicht wiederherstellen. Den monatlichen Lauf der Regel führt die App selbst aus, nach einer Sicherung.'],
};

let count = 0;

/** Knopf mit aufklappbarem Text. Der Browser öffnet und schließt ihn ohne eigenes Skript, auch mit Escape. */
export function infoButton(title, lines) {
  const id = `info-${count += 1}`;
  return `<button type="button" class="info-button" data-element="public.info.open" popovertarget="${id}" aria-label="Hinweis: ${escapeHtml(title)}">i</button><span class="info-box" id="${id}" popover role="note"><strong>${
    escapeHtml(title)}</strong>${lines.map((line) => `<span>${escapeHtml(line)}</span>`).join('')}</span>`;
}

/** Steht direkt hinter einer Überschrift oder einem Feld, nicht darin: In einem Label würde ein Klick das Feld auslösen. */
export function info(key) {
  if (!Object.hasOwn(TERMS, key)) throw new Error(`Hinweis ${key} fehlt.`);
  const [title, ...lines] = TERMS[key];
  return infoButton(title, lines);
}

export function pageKey({ area, page, id }) {
  if (page === 'work') return `${area}/work-${id}`;
  return `${area}/${{ process: 'processes', event: 'events', 'event-state': 'events' }[page] ?? page}`;
}

/** Ergänzt den Hinweis am Seitentitel, auch wenn die Seite ihn erst nach dem Laden oder neu zeichnet. `current` liefert den Schlüssel oder nichts. */
export function watchPage(content, current) {
  const add = () => {
    const page = PAGES[current()], heading = content.querySelector('h1');
    if (page && heading && !heading.nextElementSibling?.matches('.info-button')) heading.insertAdjacentHTML('afterend', infoButton(page[0], page.slice(1)));
  };
  new MutationObserver(add).observe(content, { childList: true, subtree: true });
  return add;
}
