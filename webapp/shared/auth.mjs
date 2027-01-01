// Anmeldung für die geschützten Bereiche. Die Prüfung selbst erfolgt im Backend.
export const PROTECTED_AREAS = ['customer', 'internal', 'technical', 'admin'];

/** Die Revision (audit) liest die internen Bereiche, Änderungen weist das Backend ab. */
const AUDIT_AREAS = ['internal', 'technical', 'admin'];

export const hasRole = (user, area) => !PROTECTED_AREAS.includes(area) || Boolean(user?.roles?.includes(area) || user?.roles?.includes('audit') && AUDIT_AREAS.includes(area));

async function call(action, body) {
  const response = await fetch('/api/auth/' + action, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Anmeldung nicht möglich.');
  return data.user;
}

export const currentUser = () => call('session');
export const logout = () => call('logout', {});

export function renderPasswordChange(root, forced, onSuccess) {
  root.innerHTML = '<div class="page-heading"><h1>Passwort ändern</h1><p></p></div>' +
    '<section class="detail-panel"><form data-element="portal.account.password_form" class="application-form">' +
    '<label>Bisheriges Passwort<input name="current" type="password" autocomplete="current-password" required></label>' +
    '<label>Neues Passwort (mindestens 12 Zeichen)<input name="new" type="password" autocomplete="new-password" minlength="12" required></label>' +
    '<label>Neues Passwort wiederholen<input name="repeat" type="password" autocomplete="new-password" required></label>' +
    '<button class="primary-button">Speichern</button></form><p role="status"></p></section>';
  root.querySelector('.page-heading p').textContent = forced
    ? 'Das Startpasswort muss vor der weiteren Nutzung geändert werden.'
    : 'Andere Sitzungen dieses Kontos werden beendet.';
  root.querySelector('form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    const status = root.querySelector('[role="status"]');
    if (form.get('new') !== form.get('repeat')) { status.textContent = 'Die Passwörter stimmen nicht überein.'; return; }
    try {
      await call('password', { current: form.get('current'), new: form.get('new') });
      onSuccess();
    } catch (error) { status.textContent = error.message; }
  });
}

export function renderLogin(root, user, onSuccess) {
  root.innerHTML = '<div class="page-heading"><h1>Anmelden</h1><p></p></div>' +
    '<section class="detail-panel"><form data-element="portal.account.login_form" class="application-form">' +
    '<label>Benutzername<input name="username" autocomplete="username" required></label>' +
    '<label>Passwort<input name="password" type="password" autocomplete="current-password" required></label>' +
    '<button class="primary-button">Anmelden</button></form><p role="status"></p>' +
    '<p>Als Kunde noch kein Konto oder Passwort vergessen? <a href="/#/zugang">Zugang einrichten</a>. Ohne Portal erreichen Sie uns mit einem Brief an die Adresse auf Ihren Unterlagen.</p></section>';
  root.querySelector('.page-heading p').textContent = user
    ? 'Dem angemeldeten Konto fehlt die Berechtigung für diesen Bereich.'
    : 'Dieser Bereich benötigt ein Konto.';
  root.querySelector('form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    try {
      await call('login', { username: form.get('username'), password: form.get('password') });
      onSuccess();
    } catch (error) { root.querySelector('[role="status"]').textContent = error.message; }
  });
}
