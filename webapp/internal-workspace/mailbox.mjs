/** Postfach in der internen Steuerung: Anliegen nach Frist bearbeiten, beantworten, notieren und abschließen. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { reviewBody, triageSection } from './triage.mjs';
import { entryList, messageFields, momentOf, topicOptions, upload, uploadForm, uploadMessage } from '../shared/mailbox.mjs';

const BASE = '/api/internal/conversations';

export const dueText = (item) => item.due_on ? `${item.overdue ? 'Überfällig seit' : 'Antwort bis'} ${item.due_on}` : item.state_label;

export function workRow(item) {
  return `<article class="application-card"><h3>${escapeHtml(item.subject)}${item.overdue ? ' <span class="badge">Überfällig</span>' : ''}${item.urgent ? ' <span class="badge urgent-mark">Eilig</span>' : ''}${item.unclassified ? ' <span class="badge">Einordnen</span>' : ''}</h3>
    <p>${escapeHtml([item.customer_name, item.topic_label, `zuletzt ${momentOf(item.last_at)}`, dueText(item),
    item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig'].join(' · '))}</p>
    <button type="button" class="filter" data-open="${escapeHtml(item.id)}">Anliegen öffnen</button></article>`;
}

export function workList({ waiting, others, total }) {
  const hidden = total - waiting.length - others.length;
  return `<h3>Wartet auf Antwort (${waiting.length})</h3>${waiting.map(workRow).join('') || '<p>Alle Anliegen sind beantwortet.</p>'}
    <h3>Beantwortet und abgeschlossen</h3>${others.map(workRow).join('') || '<p>Keine weiteren Anliegen.</p>'}${
    hidden > 0 ? `<p>${hidden} ältere Anliegen werden nicht angezeigt.</p>` : ''}`;
}

const INTERNAL = {
  note: (entry) => ['Interne Notiz', entry.content], closure: (entry) => ['Abgeschlossen', entry.content],
  assignment: (entry) => ['Zuständig', entry.assignee], escalation: () => ['Frist überschritten', 'Anliegen wird weitergegeben, falls möglich'],
};

function internalText(entry) {
  if (!INTERNAL[entry.kind]) return null;
  const [label, text] = INTERNAL[entry.kind](entry);
  return `${label}: <span class="claim-text">${escapeHtml(text)}</span>`;
}

export function conversationView(item, status) {
  const seen = item.reads.at(-1);
  const author = (entry) => entry.sender === 'customer' ? item.customer_name || 'Kunde' : entry.recorded_by;
  return `<button type="button" class="filter" data-close>Zur Liste</button><h2>${escapeHtml(item.subject)}</h2>
    <p>${escapeHtml([`Kunde: ${item.customer_name}`, item.topic_label, item.policy_id && item.topic !== 'contract' && `Vertrag ${item.policy_id}`, dueText(item),
    item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig'].filter(Boolean).join(' · '))}</p>
    <p>${escapeHtml(item.unread ? `${item.unread} ungelesen beim Kunden` : seen ? `Vom Kunden gelesen am ${momentOf(seen.recorded_at)}` : 'Noch nichts zu lesen für den Kunden')}</p>
    ${entryList(item.entries, 'internal', author, internalText)}
    <div data-triage>${triageSection(item, status)}</div>
    <h3>Antworten</h3><p>Für den Kunden sichtbar, auch Dateien.</p>
    <form class="application-form" data-claim="messages"><label>Nachricht <textarea name="content" rows="4" maxlength="4000" required></textarea></label>
      <button class="primary-button">Nachricht senden</button></form>${uploadForm}
    <h3>Intern</h3><p>Für den Kunden nicht sichtbar.</p>
    <form class="application-form" data-claim="notes"><label>Notiz <textarea name="content" rows="2" maxlength="4000" required></textarea></label>
      <button class="filter">Notiz speichern</button></form>
    <form class="application-form" data-claim="assignment"><label>Zuständige Person <select name="assignee" required>${item.staff.map((name) =>
    `<option${name === item.assignee ? ' selected' : ''}>${escapeHtml(name)}</option>`).join('')}</select></label><button class="filter">Zuweisen</button></form>
    ${item.state === 'closed' ? '' : `<form class="application-form" data-claim="close"><label>Begründung <input name="reason" maxlength="4000" required></label>
      <button class="filter">Ohne Nachricht abschließen</button></form>`}`;
}

const REFRESH = 5000;
const messages = { review: 'Einordnung gespeichert.', triage: 'Die KI liest die Nachricht.', messages: 'Nachricht gesendet.', notes: 'Notiz gespeichert.', assignment: 'Zuständigkeit gespeichert.', close: 'Anliegen abgeschlossen.', start: 'Nachricht gesendet.' };

const bodyOf = (action, form) => action === 'review' ? reviewBody(form) : action === 'triage' ? { invented: form.get('invented') === 'on' } : Object.fromEntries(form);

export async function mountMailbox(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Postfach</h1><p>Nachrichten der Kunden nach Frist beantworten.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-view hidden></section>
    <div data-overview><section class="detail-panel"><h2>Anliegen</h2><div data-list></div></section>
      <section class="detail-panel"><h2>Kunden anschreiben</h2><p>Nur mit nutzbarem Zugang zum Kundenportal.</p><form class="application-form" data-claim="start">
        <label>Kunde <select name="customer_id" required></select></label><label>Bezug <select name="topic" required></select></label>${messageFields}
        <button class="primary-button">Nachricht senden</button></form></section></div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-view]'), overview = find('[data-overview]');
  const customer = find('[name="customer_id"]');
  let current = null, reading = null;

  async function load() { find('[data-list]').innerHTML = workList(await request(BASE)); }
  async function loadTopics() {
    const chosen = customer.value;
    find('[name="topic"]').innerHTML = '';
    const { topics } = chosen ? await request(`/api/internal/customers/${encodeURIComponent(chosen)}/conversation-topics`) : { topics: [] };
    if (customer.value === chosen) find('[name="topic"]').innerHTML = topicOptions(topics);
  }
  function show(item) {
    current = item;
    view.hidden = !item;
    overview.hidden = Boolean(item);
    view.innerHTML = item ? conversationView(item, reading) : '';
    window.scrollTo(0, 0);
    if (item?.triage?.reading) awaitReading(item.id);
  }
  /** Zeigt das Ergebnis der KI, ohne eine begonnene Antwort zu verwerfen. */
  function awaitReading(id) {
    setTimeout(async () => {
      if (!root.isConnected || current?.id !== id) return;
      try {
        const { conversation } = await request(`${BASE}/${id}`);
        if (current?.id !== id) return;
        if (conversation.triage.reading) { awaitReading(id); return; }
        const draft = view.querySelector('[data-claim="messages"] textarea').value;
        show(conversation);
        view.querySelector('[data-claim="messages"] textarea').value = draft;
        status.textContent = 'Die KI hat die Nachricht gelesen.';
      } catch (error) { status.textContent = error.message; }
    }, REFRESH);
  }

  root.addEventListener('click', async (event) => {
    if (event.target.closest('[data-take-draft]')) {
      const field = view.querySelector('[data-claim="messages"] textarea');
      field.value = current.triage.answer.content;
      field.focus();
      return;
    }
    const open = event.target.closest('[data-open]');
    if (!open && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (open) show((await request(`${BASE}/${open.dataset.open}`)).conversation);
      else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; }
  });
  customer.addEventListener('change', () => loadTopics().catch((error) => { status.textContent = error.message; }));
  handleForms(root, status, async (action, form, element) => {
    if (action === 'attachments') {
      const file = await upload(`${BASE}/${current.id}/attachments`, form.get('file'));
      show((await request(`${BASE}/${current.id}`)).conversation);
      status.textContent = uploadMessage(file);
      return;
    }
    const { conversation } = await request(action === 'start' ? BASE : `${BASE}/${current.id}/${action}`, bodyOf(action, form));
    if (action === 'start') { element.reset(); await loadTopics(); }
    show(conversation);
    status.textContent = messages[action];
  });
  try {
    const [, { customers }, { readings }] = await Promise.all([load(), request('/api/internal/customers'), request('/api/internal/readings')]);
    reading = readings['message-triage'];
    customer.innerHTML = '<option value="">Bitte wählen</option>' + customers.map((item) =>
      `<option value="${escapeHtml(item.id)}">${escapeHtml(`${item.first_name} ${item.last_name}`)}</option>`).join('');
    if (id) show((await request(`${BASE}/${encodeURIComponent(id)}`)).conversation);
  } catch (error) { status.textContent = error.message; }
}
