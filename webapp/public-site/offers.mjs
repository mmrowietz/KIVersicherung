/** Gespeichertes Angebot über seinen Link öffnen und in der Antragsstrecke annehmen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText } from '../shared/dates.mjs';
import { money, mountApplication, termFacts } from './application.mjs';

export function offerPage(offer) {
  if (offer.status !== 'open') {
    return `<div class="page-heading"><h1>Ihr Angebot</h1></div><section class="detail-panel"><h2>${escapeHtml(offer.status_label)}</h2>
      <p>${offer.status === 'accepted' ? 'Zu diesem Angebot gibt es bereits einen Antrag.' : 'Das Angebot ist abgelaufen.'}</p>
      <p><a class="primary-button" data-element="public.offer.recalculate" href="#/antrag">Neuen Beitrag berechnen</a></p></section>`;
  }
  return `<div class="page-heading"><h1>Ihr Angebot</h1><p>Gültig bis einschließlich ${escapeHtml(dayText(offer.valid_until))}.</p></div>
    <section class="detail-panel"><p class="premium" data-element="public.offer.premium"><strong>${escapeHtml(money(offer.premium, offer.currency))}</strong> im Jahr</p>${termFacts(offer)}
      <details data-element="public.offer.contents"><summary>Leistungen</summary><ul>${(offer.contents || []).map((item) => `<li>${escapeHtml([item.title, item.description].filter(Boolean).join(': '))}</li>`).join('')}</ul></details></section>
    <div data-application></div>`;
}

export async function renderOffer(root, reference) {
  const waiting = document.createElement('p');
  waiting.textContent = 'Angebot wird geladen …';
  root.replaceChildren(waiting);
  try {
    const offer = await request(`/api/public/offers/${reference}`);
    if (!waiting.isConnected) return;
    root.innerHTML = offerPage(offer);
    if (offer.status === 'open') mountApplication(root.querySelector('[data-application]'), { offer });
  } catch (error) { if (waiting.isConnected) waiting.textContent = error.message; }
}
