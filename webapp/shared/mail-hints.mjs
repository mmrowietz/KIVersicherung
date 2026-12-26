/** Hinweise per E-Mail auf neue Post und Bestätigung der Adresse: Portal und Übersicht für Mitarbeitende. */
import { escapeHtml, request } from './claims.mjs';

const OWN = '/api/customer/mail-hints';

const ADDRESS = '/api/customer/mail-address';

function ownAddress({ email, address, code_open: codeOpen, code_hours: hours }) {
  if (address.id === 'confirmed') return `<p>Ihre Adresse ${escapeHtml(email)} ist bestätigt.</p>`;
  return `<p>${address.id === 'undeliverable' ? `Eine E-Mail an ${escapeHtml(email)} kam zurück. Bitte tragen Sie oben eine andere Adresse ein oder bestätigen Sie diese.`
    : `Ihre Adresse ${escapeHtml(email)} ist noch nicht bestätigt.`} Bis zur Bestätigung erhalten Sie wichtige Schreiben per Post.</p>
    ${codeOpen ? `<form data-element="portal.profile.mail_code_form" class="application-form" data-code><label>Code aus der E-Mail <input name="code" required maxlength="40" autocomplete="one-time-code"></label>
      <button class="primary-button">Adresse bestätigen</button></form><p>Der Code gilt ${Number(hours)} Stunden.</p>` : ''}
    <button data-element="portal.profile.mail_code_request" type="button" class="filter" data-send>${codeOpen ? 'Neuen Code senden' : 'Code an diese Adresse senden'}</button>`;
}

export function ownMail(mail) {
  const { enabled, note } = mail;
  return `${ownAddress(mail)}<h3 class="step-subtitle">Hinweise</h3><p>${escapeHtml(note)}</p>
    <button data-element="portal.profile.mail_hints" type="button" class="${enabled ? 'filter' : 'primary-button'}" data-enabled="${!enabled}">Hinweise ${enabled ? 'abschalten' : 'anschalten'}</button>`;
}

export function mountOwnMail(root) {
  root.innerHTML = '<div data-place></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-place]'), status = root.querySelector('[role="status"]');
  const load = async (body, path = OWN) => {
    const { mail } = await request(path, body);
    place.innerHTML = ownMail(mail);
    return mail;
  };
  place.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target.closest('[data-code]'), button = form.querySelector('button');
    button.disabled = true;
    try { status.textContent = (await load({ code: form.elements.code.value }, `${ADDRESS}/confirmation`)).confirmed ? 'Ihre E-Mail-Adresse ist bestätigt.' : 'Der Code stimmt nicht.'; }
    catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  place.addEventListener('click', async (event) => {
    const send = event.target.closest('[data-send]'), button = event.target.closest('[data-enabled]');
    if (send) {
      send.disabled = true;
      try { status.textContent = (await load({}, `${ADDRESS}/code`)).sent ? 'Der Code ist unterwegs.' : 'Die E-Mail konnte nicht gesendet werden. Bitte versuchen Sie es später wieder.'; }
      catch (error) { status.textContent = error.message; send.disabled = false; }
      return;
    }
    if (!button) return;
    button.disabled = true;
    try {
      await load({ enabled: button.dataset.enabled === 'true' });
      status.textContent = 'Einstellung gespeichert.';
      place.querySelector('[data-enabled]').focus();
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
  load().catch((error) => { status.textContent = error.message; });
}

const OCCASIONS = { document: 'Neues Schreiben', message: 'Neue Nachricht' };
const at = (value) => `${escapeHtml(value.slice(0, 16).replace('T', ' '))} UTC`;

/** Adresse und Text der E-Mails werden nicht gespeichert, deshalb fehlen sie hier. */
export function staffMail({ enabled, address, default_on: defaultOn, changes, notices }) {
  const state = enabled ? 'an' : 'ab';
  return `<p>E-Mail-Adresse: ${escapeHtml(address.label)}.${address.id === 'confirmed' ? '' : ' Schreiben, deren Zugang nötig ist, gehen per Post.'}</p>
    <p>Hinweise sind ${state}geschaltet${!changes.length && enabled === defaultOn ? ' (Voreinstellung)' : ''}.${enabled ? '' : ' Schreiben, deren Zugang nötig ist, gehen per Post.'}</p>
    ${changes.length ? `<h4>Änderungen</h4><ul>${changes.map((item) => `<li>${at(item.recorded_at)} · ${item.enabled ? 'angeschaltet' : 'abgeschaltet'} ·
      ${item.channel === 'portal' ? 'vom Kunden im Portal' : `erfasst von ${escapeHtml(item.recorded_by)}: ${escapeHtml(item.reason)}`}</li>`).join('')}</ul>` : ''}
    <h4>Letzte Hinweise</h4>${notices.length ? `<ul>${notices.map((item) => `<li>${at(item.recorded_at)} · ${OCCASIONS[item.occasion]} ·
      ${item.outcome !== 'sent' ? 'fehlgeschlagen' : item.returned ? 'übergeben, unzustellbar zurückgekommen' : `übergeben (simuliert)
      <form class="inline-form" data-mail-return="${escapeHtml(item.id)}"><button class="filter">Als unzustellbar eintragen</button></form>`}</li>`).join('')}</ul>` : '<p>Noch kein Hinweis.</p>'}
    <form class="application-form" data-mail="${!enabled}"><label>Begründung <input name="reason" required maxlength="200" placeholder="etwa: Wunsch des Kunden am Telefon"></label>
      <button class="primary-button">Hinweise ${enabled ? 'abschalten' : 'anschalten'}</button></form>`;
}
