/** Angehörige melden einen Todesfall ohne Konto und laden die Sterbeurkunde hoch. Die Antwort verrät nichts über den Bestand. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { sendFile } from '../shared/mailbox.mjs';

const BASE = '/api/public/death-reports';
const CONTACT = { first_name: 'Ihr Vorname', last_name: 'Ihr Nachname', street: 'Straße', house_number: 'Hausnummer', postal_code: 'Postleitzahl', city: 'Ort' };

export function reportForm(today) {
  const day = (name, label) => `<label>${label}<input name="${name}" type="date" max="${escapeHtml(today)}" required></label>`;
  return `<form data-element="public.death.report_form" class="application-form" data-step="report">
    <fieldset><legend>Verstorbene Person</legend>
      <label>Vertragsnummer<input name="contract_number" maxlength="160" required></label>
      <label>Nachname<input name="last_name" maxlength="160" required></label>
      ${day('birth_date', 'Geburtsdatum')}${day('date_of_death', 'Todestag')}</fieldset>
    <fieldset><legend>Ihre Angaben</legend>
      <label>Ihr Verhältnis zur Person<input name="relation" maxlength="100" placeholder="z. B. Tochter, Partner, Nachlasspflege" required></label>
      ${Object.entries(CONTACT).map(([name, label]) => `<label>${label}<input name="contact_${name}" maxlength="160" required></label>`).join('')}</fieldset>
    <button class="primary-button">Todesfall melden</button></form>`;
}

export const reportBody = (form) => ({
  ...Object.fromEntries(['contract_number', 'last_name', 'birth_date', 'date_of_death', 'relation'].map((name) => [name, form.get(name).trim()])),
  contact: Object.fromEntries(Object.keys(CONTACT).map((name) => [name, form.get('contact_' + name).trim()])),
});

export function certificateForm(message) {
  return `<h2>Ihre Meldung ist eingegangen</h2><p>${escapeHtml(message)}</p>
    <form data-element="public.death.certificate_form" class="application-form" data-step="certificate">
      <label>Sterbeurkunde (PDF, JPEG oder PNG, höchstens 5 MB)<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png" required></label>
      <button class="primary-button">Urkunde senden</button></form>`;
}

export function renderDeathReport(root) {
  root.innerHTML = `<div class="page-heading"><h1>Todesfall melden</h1>
    <p>Es tut uns leid. Melden Sie hier den Tod einer versicherten Person. Bitte verwenden Sie in dieser Demo nur erfundene Angaben.</p></div>
    <section class="detail-panel"><div id="death-step"></div><p role="status" id="death-message"></p></section>`;
  const step = root.querySelector('#death-step'), message = root.querySelector('#death-message');
  let reference = '';
  step.innerHTML = reportForm(new Date().toISOString().slice(0, 10));
  step.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target), button = event.target.querySelector('button');
    button.disabled = true;
    try {
      if (event.target.dataset.step === 'report') {
        const answer = await request(BASE, reportBody(form));
        reference = answer.reference;
        step.innerHTML = certificateForm(answer.message);
        message.textContent = '';
      } else {
        const answer = await sendFile(`${BASE}/${encodeURIComponent(reference)}/certificate`, form.get('file'));
        step.innerHTML = `<h2>Vielen Dank</h2><p>${escapeHtml(answer.message)} Eine Person prüft Ihre Meldung.</p>`;
        message.textContent = '';
      }
    } catch (error) { message.textContent = error.message; button.disabled = false; }
  });
}
