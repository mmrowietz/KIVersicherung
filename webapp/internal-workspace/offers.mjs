/** Angebote in der Antragsbearbeitung: erstellen, einsehen und in einen Antrag überführen. */
import { request } from '../shared/claims.mjs';
import { customerInputs, customerOf, escapeHtml, internalTerms, offerText, riskInputs } from '../shared/offers.mjs';
import { customerQuestion, isCustomer, submissionText } from '../shared/application-confirmation.mjs';
import { frequencySelect } from '../payment-terms.mjs';

const BASE = '/api/internal/offers';

export function offerCard(offer) {
  const state = offer.status === 'open' ? `gültig bis ${offer.valid_until}` : offer.status === 'accepted' ? `Antrag ${offer.application_id}`
    : `war gültig bis ${offer.valid_until}`;
  return `<article class="application-card" data-offer="${escapeHtml(offer.id)}"><h3>Angebot · ${escapeHtml(offer.id)}</h3>
    <p>${escapeHtml(offerText(internalTerms(offer)))}</p>
    <p>${escapeHtml([offer.status_label, state, offer.channel === 'public' ? 'öffentlicher Auftritt' : `erstellt von ${offer.recorded_by}`].join(' · '))}</p>
    ${offer.status === 'open' ? `<details><summary>Als Antrag einreichen</summary><form class="application-form" data-action="accept">
      ${customerInputs()}${customerQuestion()}<button class="primary-button">Antrag einreichen</button></form></details>` : ''}</article>`;
}

export function offerList({ offers, total }) {
  const hidden = total - offers.length;
  return (offers.map(offerCard).join('') || '<p>Noch keine Angebote.</p>')
    + (hidden > 0 ? `<p>${hidden} ältere Angebote werden nicht angezeigt.</p>` : '');
}

/** `onApplication` lädt nach einer Annahme die Antragsliste neu. */
export async function mountOffers(root, onApplication) {
  root.innerHTML = `<h2>Angebote</h2><p role="status" aria-live="polite"></p>
    <details><summary>Neues Angebot erstellen</summary><form class="application-form" data-action="create">
      <label>Postleitzahl <input name="postal_code" pattern="[0-9]{5}" maxlength="5" required></label>
      <label>Geburtsdatum der ersten Person <input name="birth_date" type="date" required></label>
      <label>Familienstand <select name="family"><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
      <label>Kinder <input name="children" type="number" min="0" max="10" value="0" required></label>
      <label>Versicherungsbeginn <input name="effective_at" type="date" required></label>
      <label>Vertragsende, exklusiv (optional) <input name="effective_until" type="date"></label>
      ${frequencySelect()}<button class="primary-button">Angebot speichern</button></form></details>
    <div data-list></div>`;
  const status = root.querySelector('[role="status"]'), list = root.querySelector('[data-list]');
  const refresh = async () => { list.innerHTML = offerList(await request(BASE)); };
  root.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, data = new FormData(form), button = form.querySelector('button');
    button.disabled = true;
    try {
      if (form.dataset.action === 'create') {
        const offer = await request(BASE, { inputs: riskInputs(data), effective_at: data.get('effective_at'),
          effective_until: data.get('effective_until') || null, payment_frequency: data.get('payment_frequency') });
        status.textContent = `Angebot gespeichert, gültig bis ${offer.valid_until}.`;
        form.reset();
      } else {
        const created = await request(`${BASE}/${form.closest('[data-offer]').dataset.offer}/application`, { customer: customerOf(data),
          existing_customer: isCustomer(data) });
        status.textContent = submissionText(created);
        await onApplication();
      }
      await refresh();
    } catch (error) { status.textContent = error.message; }
    button.disabled = false;
  });
  try { await refresh(); } catch (error) { status.textContent = error.message; }
}
