/** Einsprüche in der internen Steuerung: Arbeitsliste nach Dringlichkeit, Akte und Erfassung für Kunden. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { contentField, decisionOptions, decisionText, isActive } from '../shared/disputes.mjs';
import { momentOf } from '../shared/mailbox.mjs';
import { assessmentBody, remedyBody, reviewSection, toggleFields } from './dispute-review.mjs';
import { deadlineBadges, proceedingBody, proceedingMessages, proceedingSection } from './proceedings.mjs';

const BASE = '/api/internal/disputes';
const CHANNELS = { portal: 'Kundenportal', letter: 'Brief', email: 'E-Mail', phone: 'Telefon', mailbox: 'Postfach' };

const badges = (item) => (item.overdue ? ' <span class="badge">Überfällig</span>' : '') + (item.urgent ? ' <span class="badge">Vertrag endet bald</span>' : '')
  + (item.in_proceeding ? ' <span class="badge">Im Verfahren</span>' : '') + deadlineBadges(item);
export const dueText = (item) => item.due_on ? `${item.overdue ? 'Überfällig seit' : 'Antwort bis'} ${item.due_on}` : item.state_label;
const responsible = (item) => item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig';

export function workRow(item) {
  return `<article class="application-card"><h3>${escapeHtml(item.number)}, ${escapeHtml(item.kind_label)}${badges(item)}</h3>
    <p>${escapeHtml(decisionText(item.decision))}</p>
    <p>${escapeHtml([item.customer_name, `eingegangen ${item.received_on}`, dueText(item), item.state === 'waiting' && 'Rückfrage offen', isActive(item) && responsible(item)].filter(Boolean).join(' · '))}</p>
    <button type="button" class="filter" data-open="${escapeHtml(item.id)}">Akte öffnen</button></article>`;
}

export function workList({ open, in_proceeding: outside, finished, total }) {
  const hidden = total - open.length - outside.length - finished.length;
  return `<h3>Offen (${open.length})</h3>${open.map(workRow).join('') || '<p>Kein Einspruch ist offen.</p>'}
    <h3>Einspruch beendet, Verfahren läuft (${outside.length})</h3>${outside.map(workRow).join('') || '<p>Kein Verfahren läuft.</p>'}
    <h3>Beendet</h3>${finished.map(workRow).join('') || '<p>Noch kein beendeter Fall.</p>'}${hidden > 0 ? `<p>${hidden} ältere Fälle werden nicht angezeigt.</p>` : ''}`;
}

export const intakeFields = (channels) => `<label>Eingangsweg <select name="channel" required>${channels.map((item) =>
  `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('')}</select></label>
  <label>Eingegangen am <input name="received_on" type="date" value="${today()}" max="${today()}" required></label>`;

const ENTRIES = {
  statement: (entry) => [`Vorbringen, ${CHANNELS[entry.channel]}, eingegangen ${entry.received_on}`, entry.content],
  withdrawal: (entry) => [`Rücknahme, ${CHANNELS[entry.channel]}, eingegangen ${entry.received_on}`, null],
  assignment: (entry) => ['Zuständig', entry.assignee], escalation: () => ['Frist überschritten', 'Der Fall wird weitergegeben, falls möglich'],
  question: (entry) => ['Rückfrage an den Kunden', entry.content], interim: (entry) => [`Zwischenbescheid, neuer Termin ${entry.due_on}`, entry.content],
  decision: (entry) => ['Antwort an den Kunden', entry.content],
};

function entryItem(entry) {
  const [label, text] = ENTRIES[entry.kind](entry);
  return `<li class="${entry.sender === 'customer' ? 'customer' : 'internal'}"><strong>${escapeHtml(label)}</strong>, ${
    escapeHtml(`${momentOf(entry.recorded_at)}, erfasst von ${entry.recorded_by}`)}${text ? `<br><span class="claim-text">${escapeHtml(text)}</span>` : ''}</li>`;
}

const channelList = Object.entries(CHANNELS).filter(([id]) => id !== 'portal').map(([id, label]) => ({ id, label }));

export function disputeView(item) {
  const facts = [`Kunde: ${item.customer_name}`, item.policy_id && `Vertrag ${item.policy_id}`, item.application_id && `Antrag ${item.application_id}`,
    `eingegangen ${item.received_on}`, dueText(item), isActive(item) && responsible(item)];
  return `<button type="button" class="filter" data-close>Zur Liste</button><h2>${escapeHtml(item.number)}, ${escapeHtml(item.kind_label)}${badges(item)}</h2>
    <p><strong>Es geht um:</strong> ${escapeHtml(decisionText(item.decision))}</p><p>${escapeHtml(facts.filter(Boolean).join(' · '))}</p>
    <ol class="mailbox-entries">${item.entries.map(entryItem).join('')}</ol>
    ${reviewSection(item, channelList)}
    ${proceedingSection(item)}
    ${!isActive(item) ? '' : `<h3>Zuständigkeit</h3>${item.staff.length ? `<form class="application-form" data-claim="assignment"><label>Zuständige Person <select name="assignee" required>${item.staff.map((name) =>
    `<option${name === item.assignee ? ' selected' : ''}>${escapeHtml(name)}</option>`).join('')}</select></label><button class="filter">Zuweisen</button></form>
        <p class="scope-note">Zur Auswahl stehen nur Personen, die an der Entscheidung nicht beteiligt waren${item.decision_kind === 'insurer_cancellation' ? ' und die Rolle „legal“ haben' : ''}.</p>`
    : `<p>Niemand kommt infrage. Nötig ist ein internes Konto, das an der Entscheidung nicht beteiligt war${item.decision_kind === 'insurer_cancellation' ? ' und die Rolle „legal“ hat' : ''}.</p>`}
      <h3>Für den Kunden erfassen</h3>
      <form class="application-form" data-claim="statements">${contentField('Weitere Angaben des Kunden', 3)}${intakeFields(channelList)}<button class="primary-button">Angaben speichern</button></form>
      <details><summary>Rücknahme durch den Kunden erfassen</summary><form class="application-form" data-claim="withdrawal">${intakeFields(channelList)}
        <button class="filter">Rücknahme speichern</button><p class="scope-note">Der Schutz vor Mahnung, Kündigung wegen dieses Betrags und Löschung endet. Der Kunde erhält eine Bestätigung.</p></form></details>`}`;
}

const BODIES = { assessment: assessmentBody, decision: remedyBody };
const messages = { statements: 'Angaben gespeichert.', withdrawal: 'Rücknahme gespeichert und bestätigt.', assignment: 'Zuständigkeit gespeichert.', question: 'Frage gesendet.',
  'interim-notice': 'Zwischenbescheid gesendet.', assessment: 'Bewertung gespeichert.', decision: 'Entschieden. Die Antwort ist als Schreiben erstellt.' };

export async function mountDisputes(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Einsprüche</h1><p>Einsprüche und Beschwerden der Kunden, überfällige und eilige zuerst.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-view hidden></section>
    <div data-overview><section class="detail-panel"><h2>Arbeitsliste</h2><div data-list></div></section>
      <section class="detail-panel"><h2>Einspruch erfassen</h2><p>Für Eingänge per Brief, E-Mail, Telefon oder Postfach. Auch späte und formlose Einsprüche werden angenommen.</p>
        <form class="application-form" data-claim="file"><label>Kunde <select name="customer_id"></select></label>
          <label data-application>Antragsnummer <input name="application_id" maxlength="60" autocomplete="off"></label>
          <label>Wogegen richtet er sich? <select name="decision" required></select></label>${contentField('Vorbringen des Kunden')}${intakeFields(channelList)}
          <button class="primary-button">Einspruch speichern</button></form></section></div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-view]'), overview = find('[data-overview]');
  const customer = find('[name="customer_id"]'), application = find('[name="application_id"]'), decision = find('[name="decision"]');
  let current = null;

  async function load() { find('[data-list]').innerHTML = workList(await request(BASE)); }
  async function loadDecisions() {
    const chosen = [customer.value, application.value.trim()], path = chosen[0] ? `customers/${encodeURIComponent(chosen[0])}` : `applications/${encodeURIComponent(chosen[1])}`;
    find('[data-application]').hidden = Boolean(chosen[0]);
    decision.innerHTML = decisionOptions([]);
    if (!chosen[0] && !chosen[1]) return;
    const { decisions } = await request(`/api/internal/${path}/disputable-decisions`);
    if (customer.value === chosen[0] && application.value.trim() === chosen[1]) decision.innerHTML = decisionOptions(decisions);
    status.textContent = decisions.length ? '' : 'Dazu gibt es keine Entscheidung ohne offenen Einspruch.';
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
  view.addEventListener('change', (event) => {
    const form = event.target.closest('[data-remedies]');
    if (form) toggleFields(form);
  });
  for (const field of [customer, application]) field.addEventListener('change', () => loadDecisions().catch((error) => { status.textContent = error.message; }));
  handleForms(root, status, async (action, form, element) => {
    const filed = action === 'file', body = Object.fromEntries(form), { path } = element.dataset;
    if (filed) {
      if (body.customer_id) delete body.application_id;
      else { delete body.customer_id; body.application_id = body.application_id.trim(); }
    }
    const { dispute } = path ? await request(`/api/internal/${path}`, proceedingBody(action, body))
      : await request(filed ? BASE : `${BASE}/${current.id}/${action}`, (BODIES[action] ?? ((fields) => fields))(body));
    if (filed) { element.reset(); await loadDecisions(); }
    show(dispute);
    status.textContent = filed ? `${dispute.number} ist gespeichert und bestätigt.` : (path ? proceedingMessages : messages)[action];
  });
  try {
    const [, { customers }] = await Promise.all([load(), request('/api/internal/customers')]);
    customer.innerHTML = '<option value="">Antrag ohne Kunden</option>' + customers.map((item) =>
      `<option value="${escapeHtml(item.id)}">${escapeHtml(`${item.first_name} ${item.last_name}`)}</option>`).join('');
    await loadDecisions();
    if (id) show((await request(`${BASE}/${encodeURIComponent(id)}`)).dispute);
  } catch (error) { status.textContent = error.message; }
}
