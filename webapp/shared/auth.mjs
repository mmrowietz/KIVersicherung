// Anmeldung für die geschützten Bereiche. Die Prüfung selbst erfolgt im Backend.
export const PROTECTED_AREAS = ['customer', 'internal', 'technical'];

export const hasRole = (user, area) => !PROTECTED_AREAS.includes(area) || Boolean(user?.roles?.includes(area));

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

export function renderLogin(root, user, onSuccess) {
  root.innerHTML = '<div class="page-heading"><h1>Anmelden</h1><p></p></div>' +
    '<section class="detail-panel"><form class="application-form">' +
    '<label>Benutzername<input name="username" autocomplete="username" required></label>' +
    '<label>Passwort<input name="password" type="password" autocomplete="current-password" required></label>' +
    '<button class="primary-button">Anmelden</button></form><p role="status"></p></section>';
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
