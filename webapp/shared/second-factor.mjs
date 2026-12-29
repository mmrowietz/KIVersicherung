/** Zweiter Faktor im Kundenportal: fragt nach einem Code, sobald der Server ihn verlangt, und wiederholt danach die Aktion. */
import { escapeHtml, request } from './claims.mjs';
import { dayText } from './dates.mjs';

const BASE = '/api/customer/confirmation';

/** Inhalt des Fensters. `view` ist der Stand vom Server. */
export function confirmationContent({ mail, letter, help }) {
  const open = [mail.code_open && 'aus der E-Mail', letter.code_open && 'aus dem Brief'].filter(Boolean);
  return `<h2 id="second-factor-title">Bitte bestätigen Sie, dass Sie es sind</h2>
    <p>Für diese Aktion brauchen Sie zusätzlich zum Passwort einen Code. So kommt niemand an Ihre Daten, der nur Ihr Passwort kennt.</p>
    ${open.length ? `<form data-element="portal.confirmation.code_form" class="application-form" data-code>
      <label>Code ${open.join(' oder ')} <input name="code" required maxlength="40" autocomplete="one-time-code" autocapitalize="characters" spellcheck="false"></label>
      <button class="primary-button">Bestätigen</button></form>` : ''}
    <p>${mail.available ? `<button data-element="portal.confirmation.mail" type="button" class="${open.length ? 'filter' : 'primary-button'}" data-send="mail">${mail.code_open ? 'Neuen Code per E-Mail senden' : 'Code per E-Mail senden'}</button>
      an ${escapeHtml(mail.address)}, gilt ${Number(mail.minutes)} Minuten` : 'An Ihre E-Mail-Adresse kommt zurzeit nichts an.'}</p>
    <p>${letter.available ? `<button data-element="portal.confirmation.letter" type="button" class="filter" data-send="letter">${letter.code_open ? 'Neuen Code per Post senden' : 'Code per Post senden'}</button>
      an Ihre gespeicherte Anschrift, gilt ${Number(letter.days)} Tage` : `Ein Code per Post ist erst ab ${escapeHtml(dayText(letter.available_from))} möglich, weil auch Ihr Passwort aus einem Brief stammt.`}</p>
    <p role="status" aria-live="polite"></p>
    <details><summary>Ich kann keinen Code empfangen</summary><p>${escapeHtml(help)}</p></details>
    <button data-element="portal.confirmation.cancel" type="button" class="filter" data-cancel>Abbrechen</button>`;
}

/** Öffnet das Fenster. Löst sich mit der Bestätigung auf und scheitert beim Abbruch. */
export async function askForCode() {
  let view = (await request(BASE)).confirmation;
  const dialog = document.createElement('dialog');
  dialog.className = 'second-factor stack';
  dialog.setAttribute('aria-labelledby', 'second-factor-title');
  const show = (text = '') => {
    dialog.innerHTML = confirmationContent(view);
    dialog.querySelector('[role="status"]').textContent = text;
    dialog.querySelector('input, button')?.focus();
  };
  document.body.append(dialog);
  show();
  dialog.showModal();
  return new Promise((resolve, reject) => {
    // Das Ereignis „close“ kommt erst mit dem nächsten Bildaufbau, im Hintergrund also spät. Es dient nur der Escape-Taste.
    const finish = (settle) => { settle(); dialog.close(); dialog.remove(); };
    const cancel = () => reject(new Error('Abgebrochen. Es wurde nichts gespeichert oder herausgegeben.'));
    dialog.addEventListener('close', () => { cancel(); dialog.remove(); });
    const send = async (button, path, body, text) => {
      button.disabled = true;
      try {
        view = (await request(path, body)).confirmation;
        if (view.confirmed) { finish(resolve); return; }
        show(text(view));
      } catch (error) { dialog.querySelector('[role="status"]').textContent = error.message; button.disabled = false; }
    };
    dialog.addEventListener('submit', (event) => {
      event.preventDefault();
      send(event.target.querySelector('button'), BASE, { code: event.target.elements.code.value.trim() }, () => 'Der Code stimmt nicht.');
    });
    dialog.addEventListener('click', (event) => {
      if (event.target.closest('[data-cancel]')) { finish(cancel); return; }
      const button = event.target.closest('[data-send]');
      if (button) send(button, `${BASE}/code`, { channel: button.dataset.send }, ({ sent }) => !sent ? 'Die E-Mail konnte nicht gesendet werden. Bitte wählen Sie den Brief.'
        : button.dataset.send === 'mail' ? 'Der Code ist unterwegs.' : 'Der Brief ist unterwegs. Sie können dieses Fenster schließen und den Code später eingeben.');
    });
  });
}

/** Umhüllt eine Anfrage. Verlangt der Server den zweiten Faktor, folgt das Fenster und danach dieselbe Anfrage noch einmal. */
export const confirming = (send, ask = askForCode) => async (...args) => {
  try { return await send(...args); } catch (error) {
    if (!error.confirmationRequired) throw error;
    await ask();
    return send(...args);
  }
};
