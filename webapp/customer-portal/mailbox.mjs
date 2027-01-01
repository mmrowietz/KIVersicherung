/** Postfach im Kundenportal: Nachrichten lesen, schreiben und Dateien senden. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { experience, watchForm } from '../shared/experiments.mjs';
import { entryList, messageFields, momentOf, topicOptions, upload, uploadForm, uploadMessage } from '../shared/mailbox.mjs';

const BASE = '/api/customer/conversations';
const ASK_PERSON = 'Bitte eine Person antworten lassen.';

export const stateText = (item) => item.state === 'waiting' ? `Wir antworten bis ${item.due_on}.` : item.state === 'replied' ? 'Beantwortet' : 'Abgeschlossen';

export function conversationRows(conversations) {
  return conversations.map((item) => `<article class="application-card"><h3>${escapeHtml(item.subject)}${
    item.unread ? ` <span class="badge">${Number(item.unread)} neu</span>` : ''}</h3>
    <p>${escapeHtml([item.topic_label, `zuletzt ${momentOf(item.last_at)}`, stateText(item)].join(' · '))}</p>
    <button data-element="portal.mailbox.open" type="button" class="filter" data-open="${escapeHtml(item.id)}">Öffnen</button></article>`).join('') || '<p>Noch keine Nachricht.</p>';
}

/** Auf eine automatische Antwort folgt mit einem Klick eine Person. */
const offersPerson = (item) => item.state === 'replied' && item.entries.at(-1)?.automatic;

export function conversationView(item) {
  return `<button data-element="portal.mailbox.close" type="button" class="filter" data-close>Zur Übersicht</button><h2>${escapeHtml(item.subject)}</h2>
    <p>${escapeHtml(`${item.topic_label} · seit ${dayOf(item.recorded_at)} · ${stateText(item)}`)}</p>
    ${entryList(item.entries, 'customer', (entry) => entry.sender === 'customer' ? 'Sie' : entry.automatic ? 'KI Versicherung, automatische Antwort einer KI' : 'KI Versicherung')}
    ${offersPerson(item) ? '<button data-element="portal.mailbox.ask_person" type="button" class="filter" data-ask-person>Eine Person soll antworten</button>' : ''}
    <form data-element="portal.mailbox.reply_form" class="application-form" data-claim="messages"><label>Nachricht <textarea name="content" rows="4" maxlength="4000" required></textarea></label>
      <button class="primary-button">Nachricht senden</button></form>${uploadForm}`;
}

/** Zahl ungelesener Nachrichten am Menüpunkt. Ein Fehler hier stört keine andere Seite. */
export async function showUnread() {
  try {
    const { unread } = await request(BASE);
    document.querySelectorAll('[data-route="mailbox"]').forEach((link) => {
      link.querySelector('.badge')?.remove();
      if (unread) link.insertAdjacentHTML('beforeend', ` <span class="badge">${Number(unread)} neu</span>`);
    });
  } catch { /* Das Postfach selbst zeigt den Fehler. */ }
}

const messages = '<section class="detail-panel"><h2>Nachrichten</h2><div data-list></div></section>';
const newMessage = `<section class="detail-panel"><h2>Neue Nachricht</h2><form data-element="portal.mailbox.new_form" class="application-form" data-claim="start">
        <label>Worum geht es? <select name="topic" required></select></label>${messageFields}
        <button class="primary-button">Nachricht senden</button></form></section>`;

export const overviewSections = (variant) => (variant === 'first' ? [newMessage, messages] : [messages, newMessage]).join('');

export async function mountMailbox(root) {
  const place = await experience('portal.mailbox.new_form');
  root.innerHTML = `<div class="page-heading"><h1>Postfach</h1><p>Schreiben Sie uns zu einem Vertrag, einem Schaden, einer Rechnung oder allgemein.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-view hidden></section>
    <div data-overview>${overviewSections(place.variant)}</div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-view]'), overview = find('[data-overview]');
  const started = watchForm(find('[data-claim="start"]'), place);
  addEventListener('hashchange', () => started.left(), { once: true });
  place.report('view');
  let current = null;

  async function load() {
    const { conversations, topics } = await request(BASE);
    find('[data-list]').innerHTML = conversationRows(conversations);
    find('[name="topic"]').innerHTML = topicOptions(topics);
  }
  function show(item) {
    current = item;
    view.hidden = !item;
    overview.hidden = Boolean(item);
    view.innerHTML = item ? conversationView(item) : '';
    window.scrollTo(0, 0);
  }
  const path = (action) => `${BASE}/${current.id}/${action}`;

  root.addEventListener('click', async (event) => {
    const open = event.target.closest('[data-open]'), person = event.target.closest('[data-ask-person]');
    if (!open && !person && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (person) {
        person.disabled = true;
        const { conversation } = await request(path('messages'), { content: ASK_PERSON });
        show(conversation);
        status.textContent = `Eine Person antwortet. ${stateText(conversation)}`;
        return;
      }
      if (open) {
        const { conversation } = await request(`${BASE}/${open.dataset.open}`);
        show(conversation);
        if (conversation.unread) { await request(path('read'), {}); await showUnread(); }
      } else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; if (person) person.disabled = false; }
  });
  handleForms(root, status, async (action, form, element) => {
    if (action === 'attachments') {
      const file = await upload(path('attachments'), form.get('file'));
      show((await request(`${BASE}/${current.id}`)).conversation);
      status.textContent = uploadMessage(file);
      return;
    }
    const start = action === 'start';
    const { conversation } = await request(start ? BASE : path('messages'), Object.fromEntries(form));
    if (start) { started.submitted(); element.reset(); }
    show(conversation);
    status.textContent = `Nachricht gesendet. ${stateText(conversation)}`;
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
