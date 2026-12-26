/** Anträge bestätigen: mit Code im öffentlichen Auftritt, mit Anmeldung im Kundenportal. */
import { escapeHtml, request } from './claims.mjs';

/** Frage im Antrag. Beide Antworten führen zur selben Bestätigungsseite. */
export const customerQuestion = (answer) => `<label>Sind Sie bereits Kunde bei uns? <select name="existing_customer" required>
  <option value="">Bitte auswählen</option>${[['no', 'Nein'], ['yes', 'Ja']].map(([value, label]) =>
  `<option value="${value}"${value === answer ? ' selected' : ''}>${label}</option>`).join('')}</select></label>`;

export const isCustomer = (form) => form.get('existing_customer') === 'yes';

export function confirmationForm(withCode, values = {}) {
  return `<form data-element="public.confirmation.code_form" class="application-form" data-step="prove">
    <label>Antragsnummer <input name="reference" value="${escapeHtml(values.reference)}" maxlength="60" autocomplete="off" required></label>
    ${withCode ? `<label>Code aus unserem Schreiben <input name="code" value="${escapeHtml(values.code)}" maxlength="40" autocomplete="off" autocapitalize="characters" required></label>` : ''}
    <button class="primary-button">${withCode ? 'Antrag bestätigen' : 'Antrag meinem Konto zuordnen'}</button></form>`;
}

/** `level` ist die Überschriftenebene, im Portal unter einem Abschnitt eine tiefer. */
export function startQuestion(answer, level = 3) {
  return `<h${level} tabindex="-1">Beginn und Beitrag bestätigen</h${level}>
    <p>Ihr Vertrag beginnt am ${escapeHtml(answer.effective_at)}. Der Beitrag beträgt ${escapeHtml(answer.premium)} ${escapeHtml(answer.currency)} im Jahr.</p>
    <form data-element="public.confirmation.start_form" class="application-form" data-step="start"><button class="primary-button">Beginn und Beitrag zustimmen</button>
      <button data-element="public.confirmation.edit" type="button" class="filter" data-back>Zurück</button></form>`;
}

/** Ergebnis für angemeldete Kunden. Die öffentliche Antwort nennt keinen Stand. */
export function resultText(answer) {
  if (answer.message) return answer.message;
  return { issued: `Ihr Vertrag ist erstellt und beginnt am ${answer.effective_at}. Sie finden ihn unter „Meine Verträge“.`,
    rejected: `Der Antrag ist abgelehnt. ${answer.reason ?? ''}`.trim(), expired: 'Der Antrag ist beendet.' }[answer.status]
    ?? 'Ihre Bestätigung ist gespeichert. Den Vertrag erstellen wir in Kürze.';
}

/** `onStep` erfährt den Schritt: 0 Eingabe, 1 Zustimmung, 2 Ergebnis. */
export function mountConfirmation(root, { base, withCode, onStep = () => {} }) {
  root.innerHTML = '<div data-form></div><p role="status" aria-live="polite"></p>';
  const place = root.querySelector('[data-form]'), status = root.querySelector('[role="status"]');
  let values = {}, start = null;
  const enter = () => { start = null; place.innerHTML = confirmationForm(withCode, values); onStep(0); };
  enter();
  place.addEventListener('click', (event) => { if (event.target.closest('[data-back]')) { enter(); status.textContent = ''; } });
  place.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button'), form = new FormData(event.target);
    if (event.target.dataset.step === 'prove') values = { reference: form.get('reference').trim(), code: form.get('code')?.trim() };
    button.disabled = true;
    status.textContent = '';
    try {
      const answer = await request(`${base}/${encodeURIComponent(values.reference)}/confirmation`,
        { ...(withCode && { code: values.code }), ...(start && { effective_at: start }) });
      if (answer.status === 'confirm_start') {
        start = answer.effective_at;
        place.innerHTML = startQuestion(answer, withCode ? 2 : 3);
        onStep(1);
        place.querySelector('[tabindex]').focus(); // Nicht der Knopf: Ein zweites Enter darf nicht zustimmen.
      } else {
        values = {};
        place.innerHTML = '';
        status.textContent = resultText(answer);
        onStep(2);
      }
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  });
}

const STATES = { submitted: 'Eingereicht', accepted: 'Angenommen', issued: 'Policiert', rejected: 'Abgelehnt', revoked: 'Widerrufen',
  identity_review: 'Wartet auf den Identitätsnachweis', start_confirmation: 'Wartet auf die Bestätigung des Beginns', expired: 'Beendet', legacy: 'Altbestand' };

export const applicationState = (status) => STATES[status] ?? status;

/** Meldung nach dem Einreichen in der internen Steuerung. */
export function submissionText(application) {
  return { issued: 'Vertrag und Dokumente sind erstellt.', rejected: application.reason, accepted: 'Antrag gespeichert. Der Vertrag folgt mit dem nächsten Tageslauf.' }[application.status]
    ?? `Antrag gespeichert. ${applicationState(application.status)}.`;
}

export const letterList = (letters) => letters.length ? letters.map((letter) =>
  `<details><summary>${escapeHtml(letter.title)} · ${escapeHtml(letter.recorded_at)}</summary><pre>${escapeHtml(letter.content)}</pre></details>`).join('')
  : '<p>Keine Schreiben zum Antrag.</p>';
