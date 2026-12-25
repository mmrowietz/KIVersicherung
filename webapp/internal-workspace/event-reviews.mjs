/** Prüfliste: Vertragsereignisse, die eine Regel nicht selbst abschließen konnte. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/event-reviews';

export function reviewCard(item) {
  const text = [`Police ${item.policy_id}`, `wirksam ab ${dayOf(item.occurred_at)}`, `erfasst am ${dayOf(item.recorded_at)}`,
    item.origin_label].join(' · ');
  return `<article class="application-card"><h3>${escapeHtml(item.label)}</h3><p>${escapeHtml(item.reason)}</p><p>${escapeHtml(text)}</p>
    <form class="application-form" data-id="${Number(item.id)}"><label>Begründung <input name="reason" required maxlength="200"></label>
      <button class="primary-button">Abschließen</button></form></article>`;
}

export function reviewList({ reviews, total, pending }) {
  const hidden = total - reviews.length;
  return (reviews.map(reviewCard).join('') || '<p>Kein Ereignis wartet auf eine Prüfung.</p>')
    + (hidden > 0 ? `<p>${hidden} weitere Einträge werden nicht angezeigt.</p>` : '')
    + (pending ? `<p>Noch nicht ausgewertet: ${Number(pending)}. Das übernimmt der nächste Tageslauf.</p>` : '');
}

export async function mountEventReviews(root) {
  root.innerHTML = `<div class="page-heading"><h1>Prüfliste</h1>
    <p>Vertragsereignisse, die eine fachliche Prüfung brauchen. Ein Abschluss ändert den Vertrag nicht.</p></div>
    <p role="status" aria-live="polite"></p><section class="detail-panel"><h2>Offen</h2><div data-list></div></section>`;
  const status = root.querySelector('[role="status"]'), list = root.querySelector('[data-list]');
  list.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, button = form.querySelector('button');
    button.disabled = true;
    try {
      list.innerHTML = reviewList(await request(`${BASE}/${form.dataset.id}/close`, { reason: new FormData(form).get('reason') }));
      status.textContent = 'Eintrag abgeschlossen.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { list.innerHTML = reviewList(await request(BASE)); } catch (error) { status.textContent = error.message; }
}
