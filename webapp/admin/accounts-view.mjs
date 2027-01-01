// Kontenverwaltung für die Rolle admin. Alle Regeln prüft das Backend.
import { dayOf } from '../shared/dates.mjs';

export const ROLE_LABELS = { admin: 'Admin', internal: 'Intern', technical: 'Technik', legal: 'Recht (Freigabe, nur mit Intern)', management: 'Geschäftsleitung (Beschlüsse, nur mit Intern)', audit: 'Revision (liest alles, nur allein)', customer: 'Kunde' };

export const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g,
  (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);

export async function request(path, body) {
  const response = await fetch('/api/admin/' + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Anfrage nicht möglich.');
  return data;
}

function roleFields(customers, selected = [], customerId = '') {
  return '<fieldset><legend>Rollen</legend>' + Object.entries(ROLE_LABELS).map(([role, label]) =>
    '<label><input type="checkbox" name="roles" value="' + role + '"' + (selected.includes(role) ? ' checked' : '') +
    '> ' + label + '</label>').join('') + '</fieldset><label>Kunde (nur Rolle Kunde)<select name="customer_id">' +
    '<option value="">–</option>' + customers.map((c) => '<option value="' + escapeHtml(c.id) + '"' +
    (c.id === customerId ? ' selected' : '') + '>' + escapeHtml(c.name) + '</option>').join('') + '</select></label>';
}

const passwordField = '<label>Startpasswort (mindestens 12 Zeichen)' +
  '<input name="password" type="password" autocomplete="new-password" minlength="12" required></label>';

const RIGHTS = { valid: 'gültig bis ', pending: 'wirkt noch nicht', expired: 'abgelaufen am ', overdue: 'überfällig seit ' };

function rightForms(rights) {
  return Object.entries(rights || {}).map(([role, right]) => '<form class="application-form" data-action="accounts/rights"><p>' +
    escapeHtml([ROLE_LABELS[role]?.split(' (')[0] || role, RIGHTS[right.state] + (right.state === 'pending' ? '' : right.expires_on),
      right.requested_by ? 'Antrag von ' + right.requested_by + ' wartet auf eine andere Person' : ''].filter(Boolean).join(' · ')) +
    '</p><input type="hidden" name="role" value="' + escapeHtml(role) + '"><button class="filter">' +
    (right.requested_by ? 'Antrag freigeben' : right.state === 'valid' ? 'Verlängern' : 'Freigabe beantragen') + '</button></form>').join('');
}

export function factorForm(factor) {
  if (!factor?.needed) return '';
  if (!factor.activated_at) return '<p>Zweiter Faktor: noch nicht eingerichtet</p>';
  return '<form class="application-form" data-action="accounts/second-factor"><p>' + escapeHtml(['Zweiter Faktor: seit ' + dayOf(factor.activated_at),
    factor.reset_requested_by ? 'Antrag auf Zurücksetzen von ' + factor.reset_requested_by + ' wartet auf eine andere Person' : ''].filter(Boolean).join(' · ')) +
    '</p><button class="filter">' + (factor.reset_requested_by ? 'Zurücksetzen freigeben' : 'Zweiten Faktor zurücksetzen') + '</button></form>';
}

export function accountCard(account, customers) {
  const active = !account.disabled_at;
  return '<article class="application-card" data-username="' + escapeHtml(account.username) + '"><h3>' +
    escapeHtml(account.username) + '</h3><p>' + (active ? 'Aktiv' : 'Gesperrt') +
    (account.portal_locked ? ' · Portalzugang gesperrt' : '') +
    (account.must_change_password ? ' · Passwortwechsel ausstehend' : '') + '</p>' +
    '<form class="application-form" data-action="accounts/roles">' +
    roleFields(customers, account.roles.split(','), account.customer_id) +
    '<button class="filter">Rollen speichern</button></form>' + rightForms(account.rights) + factorForm(account.second_factor) +
    '<form class="application-form" data-action="accounts/' + (active ? 'disable' : 'enable') + '">' +
    '<button class="filter">' + (active ? 'Sperren' : 'Freigeben') + '</button></form>' +
    '<details><summary>Passwort zurücksetzen</summary><form class="application-form" data-action="accounts/password">' +
    passwordField + '<button class="filter">Zurücksetzen</button></form></details></article>';
}

const OPEN = { create: 'Konto folgt mit dem Tageslauf', disable: 'Sperre folgt mit dem Tageslauf', clash: 'Benutzername gehört einem Kundenkonto, bitte prüfen' };

export function personnelSection(people) {
  const rows = people.map((p) => '<li>' + escapeHtml([p.staff_number, p.username, 'ab ' + p.starts_on, p.left_on ? 'ausgeschieden zum ' + p.left_on : '',
    OPEN[p.open] || ''].filter(Boolean).join(' · ')) + '</li>').join('');
  return '<section class="detail-panel"><h2>Personaldatei</h2><p class="scope-note">Eine Regel legt Konten nur mit der Rolle „intern“ an und sperrt sie am Austrittstag. ' +
    'Besondere Rechte vergeben Sie selbst. Neue Konten erhalten den Zugang, indem Sie das Passwort zurücksetzen.</p>' +
    '<form class="application-form" data-personnel><label>Personaldatei (JSON-Liste mit staff_number, username, starts_on, left_on)' +
    '<textarea name="people" rows="4" required></textarea></label><button class="filter">Einlesen</button></form>' +
    '<ul>' + (rows || '<li>Noch keine Einträge.</li>') + '</ul></section>';
}

export async function mountAccounts(root, message = '') {
  try {
    const [{ accounts }, { customers }, { events }, { people }] = await Promise.all(
      [request('accounts'), request('customers'), request('accounts/history'), request('personnel')]);
    root.innerHTML = '<div class="page-heading"><h1>Kontenverwaltung</h1><p>Konten und Rollen. ' +
      'Jede Änderung wird protokolliert.</p></div><p role="status"></p>' +
      '<section class="detail-panel"><h2>Neues Konto</h2><form class="application-form" data-action="accounts">' +
      '<label>Benutzername<input name="username" autocomplete="off" minlength="3" maxlength="80" required></label>' +
      passwordField + roleFields(customers) + '<p class="scope-note">Admin, Technik, Recht, Geschäftsleitung und Revision gelten 365 Tage. ' +
      'Gibt es einen weiteren Admin, muss er die Vergabe freigeben. Das gilt auch, wenn bei einem solchen Konto der zweite Faktor zurückgesetzt wird.</p><button class="primary-button">Konto anlegen</button></form></section>' +
      personnelSection(people) + '<section class="detail-panel"><h2>Konten</h2>' + accounts.map((a) => accountCard(a, customers)).join('') +
      '</section><section class="detail-panel"><details><summary>Änderungsprotokoll</summary><ul>' +
      events.map((e) => '<li>' + escapeHtml([e.recorded_at.slice(0, 19).replace('T', ' ') + ' UTC', e.username,
        e.action, e.roles, 'durch ' + e.actor].join(' · ')) + '</li>').join('') + '</ul></details></section>';
    root.querySelector('[role="status"]').textContent = message;
    root.querySelector('[data-personnel]').addEventListener('submit', async (event) => {
      event.preventDefault();
      try {
        const result = await request('personnel', { people: JSON.parse(new FormData(event.target).get('people')) });
        await mountAccounts(root, 'Personaldatei eingelesen, geänderte Stände: ' + result.changed);
      } catch (error) { root.querySelector('[role="status"]').textContent = error instanceof SyntaxError ? 'Die Datei ist kein gültiges JSON.' : error.message; }
    });
    root.querySelectorAll('form[data-action]').forEach((form) => form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const data = new FormData(form);
      const action = form.dataset.action;
      const body = { username: form.closest('[data-username]')?.dataset.username || data.get('username') };
      if (data.has('password')) body.password = data.get('password');
      if (data.has('role')) body.role = data.get('role');
      if (action === 'accounts' || action === 'accounts/roles') {
        body.roles = data.getAll('roles');
        body.customer_id = data.get('customer_id') || null;
      }
      try {
        await request(action, body);
        await mountAccounts(root, 'Gespeichert: ' + body.username);
      } catch (error) { root.querySelector('[role="status"]').textContent = error.message; }
      window.scrollTo(0, 0);
    }));
  } catch (error) {
    root.innerHTML = '<div class="notice"></div>';
    root.firstChild.textContent = error.message;
  }
}
