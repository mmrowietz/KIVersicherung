/** Hinweise per E-Mail auf neue Post: Schalter im Portal und Übersicht für Mitarbeitende. */
import { escapeHtml, request } from './claims.mjs';

const OWN = '/api/customer/mail-hints';

export function ownMail({ enabled, email, note }) {
  return `<p>${escapeHtml(note)}</p>${enabled ? `<p>Adresse: ${escapeHtml(email)}. Eine neue Adresse tragen Sie oben ein.</p>` : ''}
    <button data-element="portal.profile.mail_hints" type="button" class="${enabled ? 'filter' : 'primary-button'}" data-enabled="${!enabled}">Hinweise ${enabled ? 'abschalten' : 'anschalten'}</button>`;
}

export function mountOwnMail(root) {
  root.innerHTML = '<div data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  const load = async (body) => { place.innerHTML = ownMail((await request(OWN, body)).mail); };
  place.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-enabled]');
    if (!button) return;
    button.disabled = true;
    try {
      await load({ enabled: button.dataset.enabled === 'true' });
      status.textContent = 'Einstellung gespeichert.';
      place.querySelector('button').focus();
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  load().catch((error) => { status.textContent = error.message; });
}

const OCCASIONS = { document: 'Neues Schreiben', message: 'Neue Nachricht' };
const at = (value) => `${escapeHtml(value.slice(0, 16).replace('T', ' '))} UTC`;

/** Adresse und Text der E-Mails werden nicht gespeichert, deshalb fehlen sie hier. */
export function staffMail({ enabled, default_on: defaultOn, changes, notices }) {
  const state = enabled ? 'an' : 'ab';
  return `<p>Hinweise sind ${state}geschaltet${!changes.length && enabled === defaultOn ? ' (Voreinstellung)' : ''}.${enabled ? '' : ' Schreiben, deren Zugang nötig ist, gehen per Post.'}</p>
    ${changes.length ? `<h4>Änderungen</h4><ul>${changes.map((item) => `<li>${at(item.recorded_at)} · ${item.enabled ? 'angeschaltet' : 'abgeschaltet'} ·
      ${item.channel === 'portal' ? 'vom Kunden im Portal' : `erfasst von ${escapeHtml(item.recorded_by)}: ${escapeHtml(item.reason)}`}</li>`).join('')}</ul>` : ''}
    <h4>Letzte Hinweise</h4>${notices.length ? `<ul>${notices.map((item) => `<li>${at(item.recorded_at)} · ${OCCASIONS[item.occasion]} ·
      ${item.outcome === 'sent' ? 'übergeben (simuliert)' : 'fehlgeschlagen'}</li>`).join('')}</ul>` : '<p>Noch kein Hinweis.</p>'}
    <form class="application-form" data-mail="${!enabled}"><label>Begründung <input name="reason" required maxlength="200" placeholder="etwa: Wunsch des Kunden am Telefon"></label>
      <button class="primary-button">Hinweise ${enabled ? 'abschalten' : 'anschalten'}</button></form>`;
}
