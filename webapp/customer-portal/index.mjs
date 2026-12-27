import { mountPolicies } from '../policies-view.mjs';
import { mountConfirmation } from '../shared/application-confirmation.mjs';
import { mountMeasurement } from '../shared/experiments.mjs';
import { info } from '../shared/info.mjs';
import { mountInstantDecision } from '../shared/instant-decision.mjs';
import { mountOwnMail } from '../shared/mail-hints.mjs';
import { mountContractLink } from '../shared/portal-access.mjs';
import { mountOwnClaims } from './claims.mjs';
import { mountDisputes } from './disputes.mjs';
import { mountMailbox } from './mailbox.mjs';

const escapeHtml = (v) => String(v ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export function renderCustomerPortal(root, page) {
  if (page === 'policies') { mountPolicies(root, { customerOnly: true }); return; }
  if (page === 'claims') { mountOwnClaims(root); return; }
  if (page === 'disputes') { mountDisputes(root); return; }
  if (page === 'mailbox') { mountMailbox(root); return; }
  if (page !== 'profile') { root.innerHTML = '<p>Seite nicht gefunden.</p>'; return; }
  root.innerHTML = '<div class="page-heading"><h1>Meine Kundendaten</h1><p>Angaben zu Ihrem Konto</p></div>' +
    '<section class="detail-panel"><select id="profile-customer" hidden></select>' +
    '<div id="profile-form"></div><p id="profile-message" role="status"></p></section>' +
    '<section class="detail-panel"><h2>Hinweise per E-Mail</h2>' + info('profile.mail') + '<div id="mail-hints"></div></section>' +
    '<section class="detail-panel"><h2>Sofortbearbeitung von Schäden durch KI</h2><div id="instant-decision"></div></section>' +
    '<section class="detail-panel"><h2>Messung der Bedienung</h2>' + info('profile.measurement') + '<div id="measurement"></div></section>' +
    '<section class="detail-panel"><h2>Antrag zuordnen</h2><p>Haben Sie als Kunde einen Antrag gestellt? Ordnen Sie ihn hier Ihrem Konto zu.</p>' +
    '<div id="confirmation"></div></section>' +
    '<section class="detail-panel"><h2>Weiteren Vertrag zuordnen</h2>' + info('profile.contract') + '<p>Fehlt hier ein Vertrag? Geben Sie Nummer und Code aus dem Schreiben zu diesem Vertrag ein. ' +
    'Einen neuen Code fordern Sie unter <a href="/#/zugang">Zugang einrichten</a> an.</p><div id="contract-link"></div></section>';
  mountOwnMail(root.querySelector('#mail-hints'));
  mountInstantDecision(root.querySelector('#instant-decision'));
  mountMeasurement(root.querySelector('#measurement'));
  mountContractLink(root.querySelector('#contract-link'));
  mountConfirmation(root.querySelector('#confirmation'), { base: '/api/customer/applications', withCode: false });
  const select = root.querySelector('select'), panel = root.querySelector('#profile-form');
  const message = root.querySelector('#profile-message');
  const fields = { first_name: 'Vorname', last_name: 'Nachname', street: 'Straße', house_number: 'Hausnummer',
    postal_code: 'Postleitzahl', city: 'Ort', email: 'E-Mail' };
  let customers = [];
  function show() {
    const customer = customers.find(c => c.id === select.value);
    panel.innerHTML = customer ? `<p>Geburtsdatum: ${escapeHtml(customer.birth_date || 'nicht erfasst')}. Eine Berichtigung ist nur über den Versicherer möglich.</p><form data-element="portal.profile.change_form" class="application-form">
      ${Object.entries(fields).map(([key,label]) => `<label>${label}<input name="${key}" value="${escapeHtml(customer[key])}" required></label>`).join('')}
      <label>Wirksam ab<input name="effective_at" type="date" required></label>
      <label>Begründung<input name="reason" maxlength="500" required></label>
      <button class="primary-button">Änderung speichern</button></form>` : '';
  }
  async function load() {
    const response = await fetch('/api/customer/customers');
    if (!response.ok) throw new Error('Kundendaten konnten nicht geladen werden.');
    customers = (await response.json()).customers;
    select.innerHTML = customers.map(c =>
      `<option value="${escapeHtml(c.id)}">${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)}</option>`).join('');
    show();
  }
  select.addEventListener('change', show);
  panel.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target, f = new FormData(form);
    const changes = Object.fromEntries([...form.querySelectorAll('input[name]')]
      .filter(i => Object.hasOwn(fields, i.name) && i.value !== i.defaultValue).map(i => [i.name, i.value]));
    if (!Object.keys(changes).length) { message.textContent = 'Bitte eine Änderung angeben.'; return; }
    try {
      const response = await fetch('/api/customer/customers/' + select.value + '/changes', { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ changes, effective_at: f.get('effective_at'), reason: f.get('reason') }) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      message.textContent = 'Änderung gespeichert.';
      const id = select.value; await load(); select.value = id; show();
    } catch (error) { message.textContent = error.message; }
  });
  load().catch(error => { message.textContent = error.message; });
}
