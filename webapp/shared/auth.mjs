// Anmeldung für die geschützten Bereiche. Die Prüfung selbst erfolgt im Backend.
import { qrSvg } from './qr.mjs';

export const PROTECTED_AREAS = ['customer', 'internal', 'technical', 'admin'];

/** Die Revision (audit) liest die internen Bereiche, Änderungen weist das Backend ab. */
const AUDIT_AREAS = ['internal', 'technical', 'admin'];

export const hasRole = (user, area) => !PROTECTED_AREAS.includes(area) || Boolean(user?.roles?.includes(area) || user?.roles?.includes('audit') && AUDIT_AREAS.includes(area));

async function send(action, body) {
  const response = await fetch('/api/auth/' + action, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Anmeldung nicht möglich.');
  return data;
}

const call = async (action, body) => (await send(action, body)).user;

const codeField = (label) => '<label>' + label + '<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required></label>';

/** Schlüssel in Vierergruppen zum Abtippen. Er enthält nur Großbuchstaben und Ziffern. */
export const groupedSecret = (secret) => secret.replace(/[^A-Z2-7]/g, '').match(/.{1,4}/g).join(' ');

/** Die Anmeldung mit dem Passwort gilt nur kurz. Ist sie abgelaufen, führt ein Fehler zurück zum Anmelden statt in eine Sackgasse. */
export async function signedOut(load = currentUser) {
  try { return !await load(); } catch { return false; }
}

function onCode(root, form, action, onExpired) {
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const status = root.querySelector('[role="status"]');
    try {
      await action(new FormData(form).get('code'));
    } catch (error) {
      if (onExpired && await signedOut()) { onExpired(); return; }
      status.textContent = error.message; form.reset();
    }
  });
}

function showSetup(root, setup, onSuccess, onExpired) {
  root.innerHTML = '<ol><li>Öffnen Sie eine Authenticator-App auf Ihrem Telefon. Jede App für Codes mit sechs Ziffern passt.</li>' +
    '<li>Scannen Sie den QR-Code oder geben Sie den Schlüssel von Hand ein.</li><li>Geben Sie den angezeigten Code hier ein.</li></ol>' +
    qrSvg(setup.uri) + '<p>Schlüssel: <code>' + groupedSecret(setup.secret) + '</code></p>' +
    '<form data-staff-form class="application-form">' + codeField('Code aus der App') + '<button class="primary-button">Bestätigen</button></form><p role="status"></p>' +
    '<p class="scope-note">Geben Sie den Schlüssel nicht weiter. Nach dem Bestätigen zeigt die App ihn nicht mehr an.</p>';
  onCode(root, root.querySelector('form'), async (code) => { await call('second-factor', { code }); onSuccess(); }, onExpired);
}

/** Zweiter Schritt der Anmeldung: ``setup`` richtet die App ein, ``code`` fragt nur den Code ab. */
export async function renderSecondFactor(root, step, onSuccess, onExpired) {
  root.innerHTML = '<div class="page-heading"><h1>' + (step === 'setup' ? 'Zweiten Faktor einrichten' : 'Code eingeben') + '</h1><p>' +
    (step === 'setup' ? 'Konten der Mitarbeitenden brauchen neben dem Passwort einen Code aus einer Authenticator-App.' : 'Öffnen Sie Ihre Authenticator-App und geben Sie den aktuellen Code ein.') +
    '</p></div><section class="detail-panel"><div></div></section>';
  const panel = root.querySelector('section > div');
  if (step === 'setup') {
    try {
      showSetup(panel, (await send('second-factor-setup', {})).setup, onSuccess, onExpired);
    } catch (error) {
      if (await signedOut()) onExpired();
      else panel.textContent = error.message;
    }
    return;
  }
  panel.innerHTML = '<form data-staff-form class="application-form">' + codeField('Code') + '<button class="primary-button">Anmelden</button></form><p role="status"></p>' +
    '<p class="scope-note">Gerät verloren? Ein Admin kann den zweiten Faktor zurücksetzen.</p>';
  onCode(panel, panel.querySelector('form'), async (code) => { await call('second-factor', { code }); onSuccess(); }, onExpired);
}

/** Wechsel der Authenticator-App unter der Passwortänderung. Der alte Code belegt, dass es dieselbe Person ist. */
function appendFactorChange(root, onSuccess) {
  root.insertAdjacentHTML('beforeend', '<section class="detail-panel" data-factor-change><h2>Authenticator-App wechseln</h2><div><form data-staff-form class="application-form">' +
    codeField('Code aus der bisherigen App') + '<button class="filter">Neue App einrichten</button></form><p role="status"></p></div></section>');
  const panel = root.querySelector('[data-factor-change] > div');
  onCode(panel, panel.querySelector('form'), async (code) => showSetup(panel, (await send('second-factor-setup', { code })).setup, onSuccess));
}

export const currentUser = () => call('session');
export const logout = () => call('logout', {});
export const isStaff = (user) => Boolean(user?.roles?.some((role) => role !== 'customer'));

export function renderPasswordChange(root, forced, onSuccess, staff = false) {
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
  if (staff && !forced) appendFactorChange(root, onSuccess);
}

export function renderLogin(root, user, onSuccess, expired = false) {
  root.innerHTML = '<div class="page-heading"><h1>Anmelden</h1><p></p></div>' +
    '<section class="detail-panel"><form data-element="portal.account.login_form" class="application-form">' +
    '<label>Benutzername<input name="username" autocomplete="username" required></label>' +
    '<label>Passwort<input name="password" type="password" autocomplete="current-password" required></label>' +
    '<button class="primary-button">Anmelden</button></form><p role="status"></p>' +
    '<p>Als Kunde noch kein Konto oder Passwort vergessen? <a href="/#/zugang">Zugang einrichten</a>. Ohne Portal erreichen Sie uns mit einem Brief an die Adresse auf Ihren Unterlagen.</p></section>';
  root.querySelector('.page-heading p').textContent = user
    ? 'Dem angemeldeten Konto fehlt die Berechtigung für diesen Bereich.'
    : expired ? 'Ihre Anmeldung ist abgelaufen. Bitte melden Sie sich erneut an.' : 'Dieser Bereich benötigt ein Konto.';
  root.querySelector('form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    try {
      await call('login', { username: form.get('username'), password: form.get('password') });
      onSuccess();
    } catch (error) { root.querySelector('[role="status"]').textContent = error.message; }
  });
}
