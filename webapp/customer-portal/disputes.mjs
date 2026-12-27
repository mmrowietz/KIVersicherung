/** Einsprüche im Kundenportal: einlegen, ergänzen, zurücknehmen und den Stand verfolgen. */
import { info } from '../shared/info.mjs';
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { contentField, decisionOptions, decisionText, isActive } from '../shared/disputes.mjs';
import { momentOf } from '../shared/mailbox.mjs';

const BASE = '/api/customer/disputes';

const OUTCOMES = { granted: 'Wir geben Ihnen recht.', partly_granted: 'Wir geben Ihnen teilweise recht.', rejected: 'Wir bleiben bei unserer Entscheidung.', settled: 'Wir haben uns geeinigt.' };
const ENTRIES = { statement: 'Ihre Angaben', withdrawal: 'Zurückgenommen', question: 'Unsere Frage', decision: 'Unsere Antwort' };
const entryLabel = (entry) => entry.kind === 'interim' ? `Neuer Termin: ${entry.due_on}` : ENTRIES[entry.kind];

export const stateText = (item) => !isActive(item) ? OUTCOMES[item.state] ?? item.state_label
  : `${item.state === 'waiting' ? 'Wir haben eine Frage an Sie. ' : ''}Wir antworten bis ${item.due_on}.`;

const PROCEEDING = { running: 'läuft', decided: 'Entscheidung liegt vor', effective: 'wir setzen das Ergebnis um', provisional: 'vorläufig umgesetzt', ended: 'beendet' };

export function proceedingList(item, heading = 'Verfahren außerhalb unseres Hauses') {
  if (!item.proceedings.length) return '';
  return `<h3>${heading}</h3><ul>${item.proceedings.map((entry) => `<li>${escapeHtml([`${entry.kind_label}, ${entry.body}`,
    entry.reference && `Aktenzeichen ${entry.reference}`, PROCEEDING[entry.state], entry.outcome_label && `Ergebnis vom ${entry.decided_on}: ${entry.outcome_label}`].filter(Boolean).join(' · '))}</li>`).join('')}</ul>
    ${item.in_proceeding ? '<p class="scope-note">Solange ein Verfahren läuft, mahnen wir bestrittene Beträge nicht und löschen Ihre Daten nicht.</p>' : ''}`;
}

export function disputeRows(disputes) {
  return disputes.map((item) => `<article class="application-card"><h3>${escapeHtml(item.number)}</h3><p>${escapeHtml(decisionText(item.decision))}</p>
    <p>${escapeHtml(`Eingegangen am ${item.received_on} · ${stateText(item)}${item.in_proceeding ? ' · Ein Verfahren außerhalb unseres Hauses läuft.' : ''}`)}</p>
    <button data-element="portal.dispute.open" type="button" class="filter" data-open="${escapeHtml(item.id)}">Öffnen</button></article>`).join('') || '<p>Kein Einspruch vorhanden.</p>';
}

export function disputeView(item) {
  return `<button data-element="portal.dispute.close" type="button" class="filter" data-close>Zur Übersicht</button><h2>${escapeHtml(item.number)}</h2>
    <p>${escapeHtml(`Es geht um: ${decisionText(item.decision)}`)}</p>
    <p>${escapeHtml(`Eingegangen am ${item.received_on} · ${stateText(item)}`)}</p>
    <ol class="mailbox-entries">${item.entries.map((entry) => `<li class="${['statement', 'withdrawal'].includes(entry.kind) ? 'customer' : 'insurer'}"><strong>${escapeHtml(entryLabel(entry))}</strong>, ${
    escapeHtml(momentOf(entry.recorded_at))}${entry.content ? `<br><span class="claim-text">${escapeHtml(entry.content)}</span>` : ''}</li>`).join('')}</ol>
    ${proceedingList(item)}
    ${isActive(item) ? `<form data-element="portal.dispute.statement_form" class="application-form" data-claim="statements">${contentField(item.state === 'waiting' ? 'Ihre Antwort' : 'Weitere Angaben', 4)}<button class="primary-button">Angaben senden</button></form>
      <p class="scope-note">Dateien senden Sie über das <a href="#/mailbox">Postfach</a>. Nennen Sie dabei die Nummer ${escapeHtml(item.number)}.</p>
      <details><summary>Einspruch zurücknehmen</summary><form data-element="portal.dispute.withdrawal_form" class="application-form" data-claim="withdrawal">
        <label class="check"><input type="checkbox" required> Ich nehme ${escapeHtml(item.number)} zurück. Der Schutz vor Mahnungen endet damit.</label>
        <button class="filter">Zurücknehmen</button></form></details>`
    : `<p>${item.state === 'withdrawn' ? '' : 'Das vollständige Schreiben finden Sie bei Ihren Dokumenten. '}Mit neuen Angaben können Sie jederzeit erneut Einspruch einlegen, dann entscheidet eine andere Person.</p>`}`;
}

export async function mountDisputes(root) {
  root.innerHTML = `<div class="page-heading"><h1>Einsprüche</h1><p>Sind Sie mit einer Entscheidung nicht einverstanden? Eine unbeteiligte Person ist für Ihren Einspruch zuständig.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-view hidden></section>
    <div data-overview><section class="detail-panel"><h2>Meine Einsprüche</h2><div data-list></div></section>
      <section class="detail-panel"><h2>Einspruch einlegen</h2>${info('dispute.file')}<form data-element="portal.dispute.file_form" class="application-form" data-claim="file">
        <label>Wogegen richtet er sich? <select name="decision" required></select></label>${contentField('Was ist aus Ihrer Sicht falsch?')}
        <button class="primary-button">Einspruch senden</button>
        <p class="scope-note">Eine Frist gibt es dafür nicht. Wir bestätigen den Eingang am selben Tag und antworten innerhalb von 14 Tagen. Bestrittene Rechnungen mahnen wir bis dahin nicht. Eine Kündigung läuft weiter, wir bearbeiten den Einspruch dann vorrangig.</p></form></section></div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-view]'), overview = find('[data-overview]');
  let current = null;

  async function load() {
    const { disputes, decisions } = await request(BASE);
    find('[data-list]').innerHTML = disputeRows(disputes);
    find('[name="decision"]').innerHTML = decisionOptions(decisions);
  }
  function show(item) {
    current = item;
    view.hidden = !item;
    overview.hidden = Boolean(item);
    view.innerHTML = item ? disputeView(item) : '';
    window.scrollTo(0, 0);
  }

  root.addEventListener('click', async (event) => {
    const open = event.target.closest('[data-open]');
    if (!open && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (open) show((await request(`${BASE}/${open.dataset.open}`)).dispute);
      else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; }
  });
  handleForms(root, status, async (action, form, element) => {
    const filed = action === 'file';
    const { dispute } = await request(filed ? BASE : `${BASE}/${current.id}/${action}`, Object.fromEntries(form));
    if (filed) element.reset();
    show(dispute);
    status.textContent = filed ? `Ihr Einspruch ist unter ${dispute.number} gespeichert. ${stateText(dispute)} Die Bestätigung finden Sie bei Ihren Dokumenten.`
      : action === 'withdrawal' ? 'Der Einspruch ist zurückgenommen.' : 'Angaben gespeichert.';
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
