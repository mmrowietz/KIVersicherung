import { deathBody, deathForms } from './death-report.mjs';
import { downloadDisclosure, privacyBody, privacyForms } from './privacy.mjs';
import { today } from './shared/dates.mjs';
import { staffConsent } from './shared/instant-decision.mjs';
import { staffMail } from './shared/mail-hints.mjs';
import { accessOverview } from './shared/portal-access.mjs';

const fields = { first_name: 'Vorname', last_name: 'Nachname', street: 'Straße', house_number: 'Hausnummer',
  postal_code: 'Postleitzahl', city: 'Ort', email: 'E-Mail' };
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

export function birthDateSection(c) {
  return `<p>Geburtsdatum: ${escapeHtml(c.birth_date || 'fehlt')}</p>
      <details><summary>Geburtsdatum ${c.birth_date ? 'berichtigen' : 'ergänzen'}</summary>
        <form class="application-form" data-birth-date="${escapeHtml(c.id)}">
          <p>Alter und Beitrag aller Verträge werden ab Versicherungsbeginn neu berechnet.</p>
          <label>Geburtsdatum <input type="date" name="birth_date" value="${escapeHtml(c.birth_date)}" required></label>
          <label>Begründung <input name="reason" required maxlength="500"></label>
          <button class="primary-button">Geburtsdatum speichern</button>
        </form></details>`;
}

export async function mountCustomers(root) {
  root.innerHTML = '<h2>Gespeicherte Kunden</h2><p>Kunden behalten ihre ID bei Änderungen. Anschriftsänderungen werden für zugehörige Verträge berücksichtigt. Das Produkt entscheidet über eine neue Beitragsberechnung.</p>' +
    '<p role="status" id="customer-message"></p><div id="customer-list"></div><div id="merge-list"></div>';
  const list = root.querySelector('#customer-list');
  const message = root.querySelector('#customer-message');
  const merges = root.querySelector('#merge-list');
  let customers = [];
  async function refresh() {
    ({ customers } = await request('/api/internal/customers'));
    const options = customers.map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)} · ${escapeHtml(c.id)}</option>`).join('');
    list.innerHTML = customers.map((c) => `
      <article class="application-card"><h3>${escapeHtml(c.first_name)} ${escapeHtml(c.last_name)}</h3>
      ${c.restricted_since ? `<p><strong>Verarbeitung eingeschränkt seit ${escapeHtml(c.restricted_since)}</strong></p><p>Kunden-ID ${escapeHtml(c.id)}</p>` :
    `<p>${escapeHtml(c.street)} ${escapeHtml(c.house_number)}, ${escapeHtml(c.postal_code)} ${escapeHtml(c.city)}</p>
      <p>${escapeHtml(c.email)} · Kunden-ID ${escapeHtml(c.id)}</p>`}
      ${c.date_of_death ? `<p><strong>Verstorben gemeldet, Todestag ${escapeHtml(c.date_of_death)}</strong></p>` : ''}
      <p>Policen: ${c.policy_ids.map(escapeHtml).join(', ') || 'Keine'}</p>
      ${c.restricted_since ? '' : `<details><summary>Kundenmerkmale ändern</summary>
        <form class="application-form" data-change="${escapeHtml(c.id)}">
          ${Object.entries(fields).map(([key, label]) => `<label>${label} <input name="${key}" value="${escapeHtml(c[key])}" required></label>`).join('')}
          <label>Fachlich gültig ab <input type="date" name="effective_at" required></label>
          <label>Begründung <input name="reason" required maxlength="500"></label>
          <button class="primary-button">Neue Version speichern</button>
        </form></details>
      ${birthDateSection(c)}`}
      <details data-death-section="${escapeHtml(c.id)}"><summary>Todesfall</summary><div></div></details>
      <details data-access-section="${escapeHtml(c.id)}"><summary>Portalzugang</summary><div></div></details>
      ${c.restricted_since ? '' : `<details data-mail-section="${escapeHtml(c.id)}"><summary>Hinweise per E-Mail</summary><div></div></details>`}
      ${c.restricted_since ? '' : `<details data-consent-section="${escapeHtml(c.id)}"><summary>Sofortbearbeitung durch KI</summary><div></div></details>`}
      <details data-privacy-section="${escapeHtml(c.id)}"><summary>Datenschutz</summary><div></div></details>
      ${c.restricted_since ? '' : `<button type="button" class="primary-button" data-versions="${escapeHtml(c.id)}">Zeitverlauf anzeigen</button>`}
      <pre class="application-result"></pre></article>`).join('') || '<p>Noch keine Kunden erfasst.</p>';
    const history = await request('/api/internal/customers/merges');
    merges.innerHTML = `<h3>Kunden zusammenführen</h3>
      <form class="application-form" data-merge>
        <label>Quellkunde <select name="source_id" required><option value="">Auswählen</option>${options}</select></label>
        <label>Zielkunde <select name="target_id" required><option value="">Auswählen</option>${options}</select></label>
        <label>Begründung <input name="reason" required maxlength="500"></label>
        <button class="primary-button">Zusammenführen</button>
      </form><h3>Zusammenführungen</h3>` + history.merges.map((m) =>
      `<article class="application-card"><p>${escapeHtml(m.source_id)} → ${escapeHtml(m.target_id)} · ${escapeHtml(m.reason)}</p>
      ${m.reversed_at ? '<p>Zurückgenommen</p>' : `<form class="application-form" data-reverse="${escapeHtml(m.id)}">
        <label>Begründung <input name="reason" required maxlength="500"></label>
        <button class="primary-button">Zusammenführung zurücknehmen</button></form>`}</article>`).join('');
  }
  root.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target;
    const data = Object.fromEntries(new FormData(form));
    try {
      if (form.dataset.change) {
        const { effective_at, reason } = data;
        const changes = Object.fromEntries([...form.querySelectorAll('input[name]')]
          .filter((input) => Object.hasOwn(fields, input.name) && input.value !== input.defaultValue)
          .map((input) => [input.name, input.value]));
        if (!Object.keys(changes).length) throw new Error('Bitte mindestens ein Merkmal ändern.');
        await request('/api/internal/customers/' + form.dataset.change + '/changes', { changes, effective_at, reason });
      } else if (form.dataset.birthDate) {
        await request('/api/internal/customers/' + form.dataset.birthDate + '/birth-date', data);
      } else if (form.hasAttribute('data-death') || form.hasAttribute('data-death-retract')) {
        const base = '/api/internal/customers/' + form.closest('[data-death-section]').dataset.deathSection + '/death';
        if (form.hasAttribute('data-death')) await request(base, deathBody(new FormData(form)));
        else await request(base + '/retract', { reason: data.reason });
      } else if (form.dataset.mail) {
        await request('/api/internal/customers/' + form.closest('[data-mail-section]').dataset.mailSection + '/mail-hints',
          { enabled: form.dataset.mail === 'true', reason: data.reason });
      } else if (form.hasAttribute('data-consent-withdrawal')) {
        await request('/api/internal/customers/' + form.closest('[data-consent-section]').dataset.consentSection + '/instant-decision/withdrawal', { reason: data.reason });
      } else if (form.dataset.mailReturn) {
        await request('/api/internal/customers/' + form.closest('[data-mail-section]').dataset.mailSection + '/mail-returns', { mail_id: form.dataset.mailReturn });
      } else if (form.dataset.privacy) {
        const path = '/api/internal/customers/' + form.closest('[data-privacy-section]').dataset.privacySection + '/privacy/' + form.dataset.privacy;
        const result = await request(path, privacyBody(form));
        if (result.disclosure) downloadDisclosure(result.disclosure);
        if (result.outcome === 'rejected') {
          await refresh();
          message.textContent = 'Das Löschersuchen ist gespeichert und abgelehnt, weil noch ein Vertrag läuft.';
          return;
        }
      } else if (form.hasAttribute('data-merge')) {
        await request('/api/internal/customers/merges', data);
      } else if (form.dataset.reverse) {
        await request('/api/internal/customers/merges/' + form.dataset.reverse + '/reverse', data);
      } else return;
      message.textContent = 'Änderung gespeichert.';
      await refresh();
    } catch (error) { message.textContent = error.message; }
  });
  // „toggle“ steigt nicht auf, deshalb in der Erfassungsphase.
  root.addEventListener('toggle', async (event) => {
    const section = event.target;
    if (!section.matches('[data-death-section], [data-access-section], [data-mail-section], [data-consent-section], [data-privacy-section]') || !section.open) return;
    try {
      if (section.dataset.accessSection) {
        section.querySelector('div').innerHTML = accessOverview(
          await request('/api/internal/customers/' + section.dataset.accessSection + '/portal-access'));
        return;
      }
      if (section.dataset.mailSection) {
        section.querySelector('div').innerHTML = staffMail(
          (await request('/api/internal/customers/' + section.dataset.mailSection + '/mail-hints')).mail);
        return;
      }
      if (section.dataset.consentSection) {
        section.querySelector('div').innerHTML = staffConsent(
          (await request('/api/internal/customers/' + section.dataset.consentSection + '/instant-decision')).consent);
        return;
      }
      if (section.dataset.privacySection) {
        section.querySelector('div').innerHTML = privacyForms(
          await request('/api/internal/customers/' + section.dataset.privacySection + '/privacy'));
        return;
      }
      const id = section.dataset.deathSection;
      section.querySelector('div').innerHTML = deathForms(await request('/api/internal/customers/' + id + '/death'),
        customers.filter((c) => c.id !== id && !c.date_of_death && !c.restricted_since), today());
    } catch (error) { message.textContent = error.message; }
  }, true);
  root.addEventListener('change', (event) => {
    if (event.target.name !== 'continuation') return;
    const person = event.target.form.querySelector('[data-continuation]');
    person.hidden = person.disabled = !event.target.value;
  });
  root.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-versions]');
    if (!button) return;
    try {
      const data = await request('/api/internal/customers/' + button.dataset.versions + '/versions');
      button.closest('article').querySelector('.application-result').textContent = JSON.stringify(data, null, 2);
    } catch (error) { message.textContent = error.message; }
  });
  try { await refresh(); } catch (error) { message.textContent = error.message; }
}
