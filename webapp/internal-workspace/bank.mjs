/** Zahlungsverkehr: Auszug einlesen, Sanktionstreffer, unklare Umsätze und Abweichungen klären. Jede Antwort enthält den ganzen Stand. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf, today } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';
import { sendFile } from '../shared/mailbox.mjs';

const BASE = '/api/internal/bank';
const KINDS = { premium: 'Guthaben', claim: 'Schadenzahlung', bank_return: 'Rücküberweisung' };
const BASES = { reference: 'im Verwendungszweck genannt', iban: 'bekanntes Konto', name: 'gleicher Name', amount: 'gleicher offener Betrag' };
const PURPOSES = { payment: 'vor einer Zahlung', screening: 'beim täglichen Abgleich' };
const money = (item) => `${item.direction === 'debit' ? '−' : ''}${item.amount} ${item.currency}`;
const text = (...parts) => escapeHtml(parts.filter(Boolean).join(' · '));
const form = (action, path, body, button, kind = 'filter') => `<form class="application-form" data-claim="${action}" data-path="${escapeHtml(path)}">${body}<button class="${kind}">${button}</button></form>`;
const fold = (title, body) => `<details><summary>${title}</summary>${body}</details>`;
const reason = '<label>Begründung <input name="reason" maxlength="200" required></label>';
const panel = (title, body, hint = '') => `<section class="detail-panel"><h2>${escapeHtml(title)}</h2>${hint}${body}</section>`;

export function hitCard(hit, canDecide, authority) {
  const path = `sanctions/hits/${Number(hit.id)}`, listed = hit.listed;
  const steps = !canDecide ? (hit.report || hit.outcome === 'excluded' ? '' : '<p>Klären darf ihn nur die Rolle „legal“.</p>') : hit.report ? '' : [
    hit.outcome === 'excluded' ? '' : fold('Andere Person, Zahlungen freigeben', form('hit-excluded', `${path}/decision`, `<input type="hidden" name="outcome" value="excluded">${reason}`, 'Treffer ausschließen')),
    hit.outcome === 'confirmed' ? '' : fold('Es ist die gelistete Person', form('hit-confirmed', `${path}/decision`, `<input type="hidden" name="outcome" value="confirmed">${reason}`, 'Treffer bestätigen')),
    hit.outcome === 'confirmed' ? form('hit-report', `${path}/report`, `<label>Gemeldet am <input name="submitted_on" type="date" value="${today()}" max="${today()}" required></label>`, `Meldung an ${escapeHtml(authority)} eintragen`, 'primary-button') : ''].join('');
  return `<article class="application-card"><h3>${text(`Treffer ${hit.id}`, hit.report ? 'gemeldet' : hit.outcome_label)}</h3>
    <dl class="bank-compare"><dt>Geprüft</dt><dd>${text(hit.name, hit.birth_date ? `geboren ${hit.birth_date}` : 'Geburtsdatum unbekannt', `${PURPOSES[hit.purpose] ?? hit.purpose} am ${hit.effective_at}`)}</dd>
      <dt>Auf der Liste</dt><dd>${text(listed.names.join(', '), listed.birth_dates.length ? `geboren ${listed.birth_dates.join(' oder ')}` : 'ohne Geburtsdatum', listed.countries.join(', '), hit.reference, hit.programme)}</dd>
      <dt>Warum</dt><dd>${text(hit.rule)}</dd></dl>
    ${hit.decisions.map((entry) => `<p>${text(entry.outcome === 'excluded' ? 'Ausgeschlossen' : 'Bestätigt', entry.recorded_by, dayOf(entry.recorded_at), entry.reason)}</p>`).join('')}
    ${hit.report ? `<p>${text(`Gemeldet am ${hit.report.submitted_on}`, hit.report.authority, hit.report.recorded_by)}</p>` : ''}${steps}</article>`;
}

export function entryCard(entry) {
  const path = `bank/entries/${Number(entry.id)}`, debit = entry.direction === 'debit';
  const people = entry.candidates.map((item) => `<li>${text(item.name, BASES[item.basis] ?? item.basis)}</li>`).join('');
  return `<article class="application-card"><h3>${text(`${debit ? 'Abbuchung' : 'Eingang'} vom ${entry.booked_on}`, money(entry))}</h3>
    <p>${text(entry.party_name ?? 'Ohne Namen', entry.iban, entry.purpose ? `„${entry.purpose}“` : 'ohne Verwendungszweck')}</p>
    <p>${escapeHtml(entry.reason_label)}</p>
    ${people ? `<p>Mögliche Zahler, sie werden so lange nicht gemahnt:</p><ul>${people}</ul>` : ''}
    ${entry.conversation_id ? `<p><a href="#/mailbox/${escapeHtml(entry.conversation_id)}">Der Kunde ist im Postfach gefragt</a></p>` : ''}
    ${form('assignment', `${path}/assignment`, `<label>${debit ? 'Rechnung oder Vertrag des zurückgegebenen Eingangs' : 'Rechnung, Vertrag oder Schaden'} <input name="number" maxlength="200" required></label>${reason}`, debit ? 'Rücklastschrift buchen' : 'Zuordnen und buchen', 'primary-button')}
    ${entry.returnable ? fold('An den Absender zurücküberweisen', form('return', `${path}/return`, reason, `${escapeHtml(money(entry))} zurücküberweisen`)) : ''}
    ${fold('Gehört zu keinem Vertrag', form('explanation', `${path}/explanation`, reason, 'Ohne Buchung abschließen'))}</article>`;
}

export function deviationCard(item) {
  return `<article class="application-card"><h3>${escapeHtml(item.label)}</h3><p>${escapeHtml(item.text)}</p>
    ${fold('Abweichung erklären', form('deviation', 'bank/deviations', `<input type="hidden" name="kind" value="${escapeHtml(item.kind)}"><input type="hidden" name="subject" value="${escapeHtml(item.subject)}">${reason}`, 'Erklärung speichern'))}</article>`;
}

const orderState = (order) => !order.outcomes ? (order.iban ? 'noch nicht im Kontoauszug' : 'ohne Konto, wird nicht abgeglichen') : order.outcomes.includes('returned_payout') ? 'kam zurück' : order.outcomes.includes('confirmed') ? 'ausgeführt' : 'noch nicht im Kontoauszug';
const table = (caption, heads, rows) => `<div class="application-intervals"><table><caption>${caption}</caption><thead><tr>${heads.map((head) => `<th scope="col">${head}</th>`).join('')}</tr></thead>
  <tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

/** Offenes steht oben, der Verlauf eingeklappt darunter. */
export function bankView(data) {
  const { sanctions } = data, open = sanctions.hits.filter((hit) => !hit.outcome || hit.outcome === 'confirmed' && !hit.report), closed = sanctions.hits.filter((hit) => !open.includes(hit));
  const cards = (items, show) => items.map(show).join(''), card = (hit) => hitCard(hit, data.can_decide, sanctions.authority);
  const list = sanctions.list ? `Liste vom ${sanctions.list.issued_on}, abgerufen am ${sanctions.list.refreshed_on}, ${sanctions.list.entry_count} Einträge` : 'Noch keine Liste abgerufen. Der erste Abruf folgt im Tageslauf oder vor der ersten Zahlung.';
  const last = data.reconciled ? `Zuletzt verglichen am ${data.reconciled.on}, ${data.reconciled.covered_until ? `Auszüge bis ${data.reconciled.covered_until}` : 'noch ohne Auszug'}.` : 'Noch nicht verglichen. Der Tageslauf vergleicht nach dem ersten Auszug.';
  return `${data.standing === 'running' ? '' : `<p class="bank-alert"><strong>Die Zuordnung arbeitet gerade nicht.</strong> Eingelesene Umsätze warten, solange wird niemand gemahnt. <a href="#/oversight">Automatische Abläufe</a></p>`}
    ${panel('Kontoauszug einlesen', `<p>${escapeHtml(`Demokonto ${data.account}. Auszüge echter Konten werden abgelehnt.`)}</p>
      <form class="application-form" data-claim="statement"><label>Datei im Format camt.053 <input name="file" type="file" accept=".xml" required></label><button class="primary-button">Einlesen und zuordnen</button></form>`, info('bank.statement'))}
    ${panel(`Mögliche Sanktionstreffer (${open.length})`, `${cards(open, card) || '<p>Kein offener Treffer.</p>'}<p class="scope-note">${escapeHtml(list)}. Die Liste ist erfunden.</p>${closed.length ? fold(`Geklärt (${closed.length})`, cards(closed, card)) : ''}`, info('bank.sanctions'))}
    ${panel(`Unklare Umsätze (${data.waiting.length})`, cards(data.waiting, entryCard) || '<p>Alle Umsätze sind zugeordnet.</p>')}
    ${panel(`Abweichungen zwischen Bank und Buchung (${data.deviations.length})`, `${cards(data.deviations, deviationCard) || '<p>Keine Abweichung.</p>'}<p class="scope-note">${escapeHtml(last)}</p>`)}
    ${panel('Verlauf', [
    data.recent.length ? fold('Zugeordnete Umsätze', table('Die letzten 50 zugeordneten Umsätze', ['Tag', 'Betrag', 'Gegenseite', 'Ergebnis', 'Grund', 'Von'], data.recent.map((item) => [item.booked_on, money(item), item.party_name ?? '–', item.outcome_label, item.reason, item.recorded_by]))) : '',
    data.orders.length ? fold('Zahlungsaufträge', table('Die letzten 50 Zahlungsaufträge, Auszahlungen sind simuliert', ['Nummer', 'Tag', 'Art', 'Empfänger', 'Konto', 'Betrag', 'Stand'], data.orders.map((item) => [item.number, item.effective_at, KINDS[item.kind], item.recipient, item.iban ?? '–', money(item), orderState(item)]))) : '',
    data.statements.length ? fold('Kontoauszüge', table('Die letzten 20 Auszüge', ['Auszug', 'Zeitraum', 'Anfang', 'Ende', 'Umsätze', 'Von'], data.statements.map((item) => [item.reference, `${item.opened_on} bis ${item.closed_on}`, item.opening, item.closing, item.entry_count, item.recorded_by]))) : '',
  ].join('') || '<p>Noch kein Auszug eingelesen.</p>')}`;
}

export function importMessage(result) {
  if (result.known_file) return 'Diesen Auszug kennt die App schon. Es wurde nichts gebucht.';
  const failed = result.failed ? ` ${result.failed} ließen sich nicht verarbeiten, der nächste Tageslauf versucht es erneut.` : '';
  return `Auszug ${result.reference} eingelesen: ${result.new} von ${result.entries} Umsätzen sind neu, ${result.assigned} zugeordnet, ${result.unclear} unklar.${failed}`;
}

const messages = { assignment: 'Umsatz gebucht.', return: 'Rücküberweisung beauftragt.', explanation: 'Umsatz abgeschlossen.', deviation: 'Erklärung gespeichert.',
  'hit-excluded': 'Treffer ausgeschlossen. Zahlungen an diese Person sind wieder möglich.', 'hit-confirmed': 'Treffer bestätigt. Zahlungen bleiben angehalten, bitte sofort melden.', 'hit-report': 'Meldung eingetragen.' };

export async function mountBank(root) {
  root.innerHTML = `<div class="page-heading"><h1>Zahlungsverkehr</h1><p>Kontoauszüge zuordnen, Zahlungen prüfen und Unklares klären.</p></div><p role="status" aria-live="polite"></p><div data-bank></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-bank]');
  handleForms(root, status, async (action, fields, element) => {
    const data = action === 'statement' ? await sendFile(`${BASE}/statements`, fields.get('file')) : await request(`/api/internal/${element.dataset.path}`, Object.fromEntries(fields));
    content.innerHTML = bankView(data);
    status.textContent = action === 'statement' ? importMessage(data.result) : messages[action];
    window.scrollTo(0, 0);
  });
  try { content.innerHTML = bankView(await request(BASE)); } catch (error) { status.textContent = error.message; }
}
