/** Vertragsübertragungen: Fälle, die eine Regel nicht selbst entschieden hat, und der Stand der übrigen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/transfers';

const person = (p) => `${p.first_name} ${p.last_name}, ${p.street} ${p.house_number}, ${p.postal_code} ${p.city}${p.birth_date ? `, geboren am ${p.birth_date}` : ''}`;

function decision(item) {
  const choice = item.customer ? '' : `<label>Bestehender Kunde <select name="customer_id"><option value="">Keiner</option>${item.candidates.map((c) =>
    `<option value="${escapeHtml(c.id)}">${escapeHtml(person(c))}</option>`).join('')}</select></label>
    <label class="check"><input type="checkbox" name="create_new"> Keiner passt, neu anlegen</label>`;
  return `<form class="application-form" data-id="${escapeHtml(item.reference)}">${choice}
    <p>Annehmen hebt auch eine Ablehnung der Regel auf. Die Widerrufsfrist der neuen Person beginnt neu.</p>
    <label>Begründung <input name="reason" required maxlength="200"></label>
    <button class="primary-button" value="accept">Annehmen</button> <button class="filter" value="reject">Ablehnen</button></form>`;
}

export function transferCard(item) {
  const who = item.customer ? person(item.customer) : item.person ? person(item.person) : 'Noch niemand';
  const terms = item.takes_effect ? `<p>Wirksam ab ${escapeHtml(item.takes_effect)}${item.premium ? ` · Jahresbeitrag ${escapeHtml(item.premium)} ${escapeHtml(item.currency)}` : ''}
    · Familienstand ${escapeHtml(item.family)} · Kinder ${escapeHtml(item.children)}</p>` : '';
  const steps = item.steps.map((s) => `<li>${escapeHtml(dayOf(s.recorded_at))} · ${escapeHtml(s.state_label)}: ${escapeHtml(s.reason)}</li>`).join('');
  return `<article class="application-card"><h3>Police ${escapeHtml(item.policy_id)} · ${escapeHtml(item.state_label)}</h3>
    <p>Bisher: ${escapeHtml(person(item.previous))}</p><p>Neu: ${escapeHtml(who)}</p>${terms}${steps ? `<ul>${steps}</ul>` : ''}
    ${item.state === 'referred' ? decision(item) : ''}</article>`;
}

export function transferList({ cases }) {
  return cases.map(transferCard).join('') || '<p>Keine Übertragung erfasst.</p>';
}

export async function mountTransfers(root) {
  root.innerHTML = `<div class="page-heading"><h1>Übertragungen</h1>
    <p>Kunden übertragen Verträge selbst. Hier entscheiden Sie nur die Fälle, die bei einer Person liegen.</p></div>
    <p role="status" aria-live="polite"></p><section class="detail-panel" data-list></section>`;
  const status = root.querySelector('[role="status"]'), list = root.querySelector('[data-list]');
  list.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, button = event.submitter, data = new FormData(form);
    button.disabled = true;
    try {
      list.innerHTML = transferList(await request(`${BASE}/${encodeURIComponent(form.dataset.id)}/resolve`, { decision: button.value, reason: data.get('reason'),
        ...(data.get('customer_id') ? { customer_id: data.get('customer_id') } : {}), ...(data.get('create_new') ? { create_new: true } : {}) }));
      status.textContent = button.value === 'accept' ? 'Angenommen.' : 'Abgelehnt.';
    } catch (error) { status.textContent = error.message; button.disabled = false; }
    window.scrollTo(0, 0);
  });
  try { list.innerHTML = transferList(await request(BASE)); } catch (error) { status.textContent = error.message; }
}
