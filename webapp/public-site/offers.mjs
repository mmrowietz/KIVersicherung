/** Angebot im öffentlichen Auftritt: nach einer Berechnung speichern und über den Link in einen Antrag überführen. */
import { request } from '../shared/claims.mjs';
import { customerInputs, customerOf, escapeHtml, offerText } from '../shared/offers.mjs';
import { customerQuestion, isCustomer } from '../shared/application-confirmation.mjs';
import { showDocuments } from '../shared/application-documents.mjs';
import { frequencySelect } from '../payment-terms.mjs';

const BASE = '/api/public/offers';

export const offerLink = (reference) => `#/angebot/${reference}`;

export function savedOffer(offer) {
  return `<p>Angebot gespeichert: ${escapeHtml(offerText(offer))}. Gültig bis ${escapeHtml(offer.valid_until)}.</p>
    <p><a href="${escapeHtml(offerLink(offer.reference))}">Angebot öffnen</a>. Bitte bewahren Sie diesen Link auf. Wer ihn kennt, kann das Angebot sehen und annehmen.</p>`;
}

/** Erscheint nach einer Berechnung und verwendet deren Angaben. */
export function mountSaveOffer(root, { product, version, inputs }) {
  root.innerHTML = `<h3>Angebot speichern</h3><form class="application-form">
    <label>Versicherungsbeginn <input name="effective_at" type="date" required></label>${frequencySelect()}
    <button class="primary-button">Angebot speichern</button></form>
    <p class="panel-copy">Maßgeblich ist das Alter bei Versicherungsbeginn.</p><div role="status" aria-live="polite"></div>`;
  const form = root.querySelector('form'), status = root.querySelector('[role="status"]'), button = form.querySelector('button');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    button.disabled = true;
    try {
      status.innerHTML = savedOffer(await request(BASE, { product, version, inputs, effective_at: data.get('effective_at'),
        payment_frequency: data.get('payment_frequency') }));
    } catch (error) { status.textContent = error.message; }
    button.disabled = false;
  });
}

export function offerPage(offer) {
  const open = offer.status === 'open';
  return `<div class="page-heading"><h1>Ihr Angebot</h1><p>Fiktives Demoangebot. Regeln prüfen den Antrag sofort.</p></div>
    <section class="detail-panel"><h2>${escapeHtml(offer.status_label)}</h2>
      ${open ? `<p>${escapeHtml(offerText(offer))}</p><p>Gültig bis ${escapeHtml(offer.valid_until)}.</p>
      <h3>Leistungen</h3><ul>${(offer.contents || []).map((item) => `<li>${escapeHtml([item.title, item.description].filter(Boolean).join(': '))}</li>`).join('')}</ul>`
    : `<p>${offer.status === 'accepted' ? 'Zu diesem Angebot gibt es bereits einen Antrag.' : 'Das Angebot ist abgelaufen.'}</p>
      <a href="#/produkte">Neuen Beitrag berechnen</a>`}</section>
    ${open ? `<section class="detail-panel"><h2>Antrag stellen</h2><form class="application-form">${customerInputs()}${customerQuestion()}
      <button class="primary-button">Weiter zu den Unterlagen</button></form><div data-documents></div></section>` : ''}<p role="status" aria-live="polite"></p>`;
}

export async function renderOffer(root, reference) {
  const waiting = document.createElement('p');
  waiting.textContent = 'Angebot wird geladen …';
  root.replaceChildren(waiting);
  let offer;
  try { offer = await request(`${BASE}/${reference}`); } catch (error) {
    if (waiting.isConnected) waiting.textContent = error.message;
    return;
  }
  if (!waiting.isConnected) return;
  root.innerHTML = offerPage(offer);
  const form = root.querySelector('form'), status = root.querySelector('[role="status"]');
  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    status.textContent = '';
    const data = new FormData(form);
    try {
      await showDocuments(root.querySelector('[data-documents]'), `${BASE}/${reference}/information`, {}, {
        submit: async (consents) => {
          const result = await request(`${BASE}/${reference}/application`, { customer: customerOf(data), existing_customer: isCustomer(data), consents });
          form.closest('section').remove();
          root.querySelector('h2').textContent = 'Angenommen';
          status.textContent = `Antragsnummer: ${result.reference}. ${result.message}`;
        },
        onBack: () => { form.hidden = false; status.textContent = ''; },
        onError: (error) => { status.textContent = error.message; } });
      form.hidden = true;
    } catch (error) { status.textContent = error.message; }
    button.disabled = false;
  });
}
