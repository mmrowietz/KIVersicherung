/** Dokumentenversand: Übersicht und Klärung gescheiterter oder ruhender Aufträge. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/deliveries';

export function countText({ pending, held, failed, closed, delivered }) {
  return `Zugestellt: ${delivered.portal} im Kundenportal, ${delivered.post} per Post (simuliert) · Ausstehend: ${pending} · `
    + `Ruhend: ${held} · Fehlgeschlagen: ${failed} · Ohne Zustellung geschlossen: ${closed}`;
}

export function deliveryCard(item) {
  const text = [item.state_label, item.failure_label, item.attempts && `${item.attempts} Versuche`,
    `erstellt am ${dayOf(item.recorded_at)}`, `Police ${item.policy_id}`].filter(Boolean).join(' · ');
  return `<article class="application-card"><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(text)}</p>
    <form class="application-form" data-id="${Number(item.id)}"><label>Begründung <input name="reason" required maxlength="200"></label>
      ${item.state === 'failed' ? '<button class="primary-button" value="retry">Erneut versuchen</button>' : ''}
      <button class="filter" value="close">Ohne Zustellung schließen</button></form></article>`;
}

export function deliveryList({ deliveries, total }) {
  const hidden = total - deliveries.length;
  return (deliveries.map(deliveryCard).join('') || '<p>Kein Auftrag wartet auf Klärung.</p>')
    + (hidden > 0 ? `<p>${hidden} weitere Aufträge werden nicht angezeigt.</p>` : '');
}

const messages = { retry: 'Freigegeben. Der nächste Tageslauf versucht den Versand erneut.', close: 'Auftrag geschlossen.' };

export async function mountDeliveries(root) {
  root.innerHTML = `<div class="page-heading"><h1>Versand</h1>
    <p>Der Tageslauf stellt neue Dokumente im Kundenportal oder per Post zu. Ins Portal gehen wichtige Schreiben nur mit einem Hinweis per E-Mail. Post und E-Mail sind simuliert.</p></div>
    <p role="status" aria-live="polite"></p><section class="detail-panel"><h2>Übersicht</h2><p data-counts></p></section>
    <section class="detail-panel"><h2>Zur Klärung</h2><div data-list></div></section>`;
  const status = root.querySelector('[role="status"]');
  const show = (result) => {
    root.querySelector('[data-counts]').textContent = countText(result.counts);
    root.querySelector('[data-list]').innerHTML = deliveryList(result);
  };
  root.querySelector('[data-list]').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, action = event.submitter?.value || 'close';
    const buttons = form.querySelectorAll('button');
    buttons.forEach((button) => { button.disabled = true; });
    try {
      show(await request(`${BASE}/${form.dataset.id}/${action}`, { reason: new FormData(form).get('reason') }));
      status.textContent = messages[action];
    } catch (error) {
      status.textContent = error.message;
      buttons.forEach((button) => { button.disabled = false; });
    }
    window.scrollTo(0, 0);
  });
  try { show(await request(BASE)); } catch (error) { status.textContent = error.message; }
}
