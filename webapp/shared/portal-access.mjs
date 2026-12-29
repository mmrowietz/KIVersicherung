/** Zugang zum Kundenportal: Code einlösen, neuen Code anfordern, weiteren Vertrag zuordnen und interne Übersicht. */
import { escapeHtml, request } from './claims.mjs';

const contractField = (value) => `<label>Vertragsnummer <input name="contract_number" value="${escapeHtml(value)}" maxlength="60" autocomplete="off" spellcheck="false" required></label>`;
const codeField = '<label>Code aus unserem Schreiben <input name="code" maxlength="40" autocomplete="off" autocapitalize="characters" spellcheck="false" required></label>';

export const codeForm = (values = {}, button = 'Weiter') =>
  `<form data-element="public.access.code_form" class="application-form" data-step="code">${contractField(values.contract_number)}${codeField}<button class="primary-button">${button}</button></form>`;

export const requestForm = () => `<form data-element="public.access.request_form" class="application-form" data-step="request">${contractField()}
  <label>Nachname <input name="last_name" maxlength="160" autocomplete="family-name" required></label>
  <button class="primary-button">Code per Post anfordern</button></form>`;

/** Auswahl nach dem richtigen Code: eigenes neues Konto oder neues Passwort für ein vorhandenes. */
export function accountForm({ account, usernames }) {
  const name = account === 'new'
    ? '<label>Benutzername <input name="username" minlength="3" maxlength="80" autocomplete="username" required></label>'
    : `<label>Ihr Konto <select name="username" autocomplete="username">${usernames.map((item) => `<option>${escapeHtml(item)}</option>`).join('')}</select></label>`;
  return `<h3>${account === 'new' ? 'Benutzername und Passwort wählen' : 'Neues Passwort wählen'}</h3>
    ${account === 'new' ? '' : '<p>Alle bisherigen Anmeldungen enden.</p>'}
    <form data-element="public.access.account_form" class="application-form" data-step="account">${name}
      <label>Passwort (mindestens 12 Zeichen) <input name="password" type="password" autocomplete="new-password" minlength="12" maxlength="200" required></label>
      <label>Passwort wiederholen <input name="repeat" type="password" autocomplete="new-password" required></label>
      <button class="primary-button">Speichern</button> <button data-element="public.access.back" type="button" class="filter" data-back>Zurück</button></form>`;
}

export function mountAccess(root) {
  root.innerHTML = `<div class="page-heading"><h1>Zugang einrichten</h1>
      <p>Mit dem Code aus unserem Schreiben richten Sie Ihr Kundenportal ein oder wählen ein neues Passwort.</p></div>
    <section class="detail-panel"><h2>Code eingeben</h2><div data-place></div><p role="status" aria-live="polite" data-status></p></section>
    <section class="detail-panel"><h2>Kein Code oder Passwort vergessen?</h2>
      <p>Wir senden Ihnen einen neuen Code an Ihre gespeicherte Anschrift. Er ersetzt den bisherigen.</p>
      ${requestForm()}<p role="status" aria-live="polite" data-request-status></p></section>
    <section class="detail-panel"><h2>Ohne Portal</h2>
      <p>Sie brauchen kein Portal, um Ihre Rechte zu nutzen. Schreiben Sie uns einen Brief an die Adresse auf Ihren Unterlagen, etwa für eine Kündigung, eine neue Anschrift oder eine Auskunft über Ihre Daten. Eine Person erledigt es für Sie.</p></section>`;
  const place = root.querySelector('[data-place]'), status = root.querySelector('[data-status]');
  let values = {};
  const enter = () => { place.innerHTML = codeForm(values); };
  enter();
  place.addEventListener('click', (event) => { if (event.target.closest('[data-back]')) { enter(); status.textContent = ''; } });
  place.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target), button = event.target.querySelector('button');
    status.textContent = '';
    if (event.target.dataset.step === 'code') values = { contract_number: form.get('contract_number').trim(), code: form.get('code').trim() };
    else if (form.get('password') !== form.get('repeat')) { status.textContent = 'Die Passwörter stimmen nicht überein.'; return; }
    button.disabled = true;
    try {
      const answer = await request('/api/public/access/activation',
        { ...values, ...(event.target.dataset.step === 'account' && { username: form.get('username').trim(), password: form.get('password') }) });
      if (answer.status === 'choose') { place.innerHTML = accountForm(answer); return; }
      values = {};
      place.innerHTML = '<p><a data-element="public.access.login" class="primary-button" href="/kundenportal">Zur Anmeldung</a></p>';
      status.textContent = answer.account === 'new' ? 'Ihr Zugang ist eingerichtet. Auf neue Post weisen wir Sie per E-Mail hin. Das können Sie unter „Meine Daten“ abschalten.' : 'Ihr neues Passwort ist gespeichert.';
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  root.querySelector('[data-step="request"]').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target), button = event.target.querySelector('button'), answer = root.querySelector('[data-request-status]');
    button.disabled = true;
    try {
      answer.textContent = (await request('/api/public/access/code', { contract_number: form.get('contract_number').trim(), last_name: form.get('last_name').trim() })).message;
    } catch (error) { answer.textContent = error.message; }
    button.disabled = false;
  });
}

/** Angemeldete Kunden ordnen einen Vertrag zu, der unter einem zweiten Datensatz geführt wird. */
export function mountContractLink(root) {
  root.innerHTML = `${codeForm({}, 'Vertrag zuordnen')}<p role="status" aria-live="polite"></p>`;
  const status = root.querySelector('[role="status"]'), form = root.querySelector('form');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(form), button = form.querySelector('button');
    button.disabled = true;
    try {
      await request('/api/customer/access/contracts', { contract_number: data.get('contract_number').trim(), code: data.get('code').trim() });
      form.reset();
      status.textContent = 'Der Vertrag gehört jetzt zu Ihrem Zugang. Sie finden ihn unter „Meine Policen“.';
    } catch (error) { status.textContent = error.message; }
    button.disabled = false;
  });
}

const ACCOUNTS = { none: 'kein Konto', own: 'Konto vorhanden', closed: 'Konto gesperrt oder mit weiteren Rollen' };
const OCCASIONS = { contract: 'Neuer Vertrag', request: 'Auf Wunsch des Kunden' };
const OUTCOMES = { sent: 'versendet', has_account: 'nicht nötig, Konto vorhanden', blocked: 'nicht versendet, Zugang gesperrt' };
const CODES = { open: 'gültig', redeemed: 'eingelöst', replaced: 'ersetzt', locked: 'nach Fehlversuchen gesperrt', expired: 'abgelaufen' };

/** Übersicht für Mitarbeitende. Der Code steht nur im versendeten Schreiben. */
export function accessOverview(view) {
  return `<p>Stand: ${ACCOUNTS[view.account]}${view.locked ? ', Portalzugang gesperrt' : ''}.</p>
    ${view.orders.length ? `<ul>${view.orders.map((order) => `<li>${escapeHtml(order.recorded_at.slice(0, 16).replace('T', ' '))} UTC · ${OCCASIONS[order.occasion]} ·
      ${OUTCOMES[order.outcome] ?? 'Versand offen'}${order.code ? ` · Code ${CODES[order.code.state]}${order.code.state === 'open' ? ` bis ${escapeHtml(order.code.expires_on)}` : ''}` : ''}</li>`).join('')}</ul>` : '<p>Keine Einladungen.</p>'}
    ${view.letters.map((letter) => `<details><summary>${escapeHtml(letter.title)}</summary><pre>${escapeHtml(letter.content)}</pre></details>`).join('')}`;
}
