/** Öffentliche Widerrufsfunktion: Angaben, ausdrückliche Bestätigung und sofortige Eingangsbestätigung. Kein Konto nötig. */
import { FIELDS, confirmForm, declarationForm, receipt } from '../shared/withdrawal.mjs';

async function send(path, body) {
  const response = await fetch('/api/public/withdrawals' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Der Widerruf konnte nicht gespeichert werden. Bitte versuchen Sie es erneut.');
  return data;
}

export function renderWithdrawal(root) {
  root.innerHTML = `<div class="page-heading"><h1>Vertrag widerrufen</h1>
    <p>Hier widerrufen Sie einen Antrag oder Vertrag. Sie erhalten sofort eine Bestätigung über den Eingang.</p></div>
    <section class="detail-panel"><div id="withdrawal-step"></div><p role="status" id="withdrawal-message"></p></section>`;
  const step = root.querySelector('#withdrawal-step'), message = root.querySelector('#withdrawal-message');
  let values = {}, answer = null;
  const show = (html) => { step.innerHTML = html; message.textContent = ''; };
  show(declarationForm());
  step.addEventListener('click', (event) => { if (event.target.closest('[data-back]')) show(declarationForm(values)); });
  step.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(event.target), button = event.target.querySelector('button'), action = event.target.dataset.step;
    const entered = Object.fromEntries(Object.keys(FIELDS).filter((name) => form.has(name)).map((name) => [name, form.get(name).trim()]));
    if (action === 'enter') { values = entered; show(confirmForm(values)); return; }
    button.disabled = true; // Ein Doppelklick soll nicht zweimal widerrufen.
    try {
      if (action === 'confirm') answer = await send('', values);
      else { answer = await send(`/${encodeURIComponent(answer.reference)}/supplement`, entered); values = { ...values, ...entered }; }
      show(receipt(answer, { values }));
      if (action === 'supplement') message.textContent = 'Berichtigte Angaben gespeichert. Der erste Eingang bleibt maßgeblich.';
    } catch (error) { message.textContent = error.message; button.disabled = false; }
  });
}
