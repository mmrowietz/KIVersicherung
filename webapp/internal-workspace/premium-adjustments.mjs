/** Beitragsanpassung im Bestand: Vorschau erstellen, durch zwei Personen der Geschäftsleitung beschließen, Umsetzung verfolgen. */
import { dayOf, today } from '../shared/dates.mjs';
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const BASE = '/api/internal/premium-adjustments';

async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Anfrage fehlgeschlagen.');
  return result;
}

export function previewForm(versions, today) {
  const tariffs = versions.filter((v) => v.adjustment_rules);
  if (!tariffs.length) return '<p>Kein Tarif sieht eine Beitragsanpassung vor.</p>';
  return `<form class="application-form" data-adjustment="preview">
    <label>Tarif <select name="tariff" required>${tariffs.map((v) =>
    `<option value="${escapeHtml(v.product + '|' + v.version)}">${escapeHtml(v.name)} ${escapeHtml(v.version)}, höchstens ${escapeHtml(v.adjustment_rules.max_percent)} %</option>`).join('')}</select></label>
    <label>Änderung in Prozent <input name="percent" required inputmode="decimal" pattern="-?[0-9]{1,2}([.,][0-9]{1,2})?" placeholder="5,00"></label>
    <label>Stichtag <input name="effective_from" type="date" min="${escapeHtml(today)}" value="${escapeHtml(today)}" required></label>
    <label>Begründung für die Mitteilung an die Kunden <input name="reason" required maxlength="200"></label>
    <button class="primary-button">Vorschau erstellen</button></form>`;
}

function stateText(item) {
  if (!item.outcome) return item.approvals.length ? `eine Zustimmung von ${item.approvals.join(', ')}, eine zweite fehlt` : 'wartet auf die Zustimmung von zwei Personen der Geschäftsleitung';
  if (item.outcome === 'rejected') return `verworfen von ${item.decided_by}: ${item.decision_reason}`;
  return `beschlossen von ${item.approvals.join(' und ') || item.decided_by}, ${item.adjusted} angepasst, ${item.skipped} entfallen, ` +
    `${item.policies - item.adjusted - item.skipped} offen`;
}

export function adjustmentCard(item, username, canApprove) {
  const own = item.approvals.includes(username);
  return `<article class="application-card" data-id="${escapeHtml(item.id)}">
    <h3>Anpassung ${escapeHtml(item.id)}: Tarif ${escapeHtml(item.product_version)}, ${escapeHtml(item.percent)} %</h3>
    <p>${escapeHtml(`Stichtag ${item.effective_at} · erstellt von ${item.recorded_by} am ${dayOf(item.recorded_at)} · ${stateText(item)}`)}</p>
    <p>${escapeHtml(`Grund: ${item.reason}`)}</p>
    <p>${escapeHtml(`Vorschau: ${item.policies} Verträge, ${item.increases} davon mit höherem Beitrag`)}</p>
    <p>${escapeHtml(`Jahresbeiträge: ${item.previous_total} auf ${item.total} ${item.currency}, Unterschied ${item.difference} ${item.currency}`)}</p>
    <button type="button" class="filter" data-contracts>Verträge anzeigen</button><div data-contract-list></div>
    ${item.outcome ? '' : `${!canApprove ? '<p>Zustimmen kann nur die Geschäftsleitung.</p>' : own ? '<p>Sie haben zugestimmt. Den Beschluss braucht eine weitere Person der Geschäftsleitung.</p>' :
    '<form class="application-form" data-adjustment="approve"><button class="primary-button">Der Anpassung zustimmen</button></form>'}
    <form class="application-form" data-adjustment="reject"><label>Begründung <input name="reason" required maxlength="200"></label>
      <button class="filter">Vorschau verwerfen</button></form>`}</article>`;
}

const outcomes = { adjusted: 'angepasst', skipped: 'entfallen' };

export function contractList(adjustment) {
  const hidden = adjustment.policies - adjustment.items.length;
  return `<ul>${adjustment.items.map((item) => `<li>${escapeHtml([`Police ${item.policy_id}`, `ab ${item.effective_at}`,
    `${item.previous_premium} auf ${item.premium} ${item.currency}`,
    item.outcome && outcomes[item.outcome] + (item.outcome === 'skipped' ? ': ' + item.decision_reason : ''),
    item.terminable_until && `Sonderkündigung bis ${item.terminable_until}`].filter(Boolean).join(' · '))}</li>`).join('')}</ul>
    ${hidden > 0 ? `<p>${hidden} weitere Verträge werden nicht angezeigt.</p>` : ''}`;
}

export function submitAdjustment(send, action, id, form) {
  if (action === 'preview') {
    const [product, version] = form.get('tariff').split('|');
    return send(BASE, { product, version, percent: form.get('percent').replace(',', '.'),
      effective_from: form.get('effective_from'), reason: form.get('reason') });
  }
  return send(`${BASE}/${id}/${action}`, action === 'reject' ? { reason: form.get('reason') } : {});
}

const messages = { preview: 'Vorschau erstellt. Es wurde kein Vertrag geändert.', reject: 'Vorschau verworfen.',
  approve: 'Zustimmung gespeichert.' };

export async function mountPremiumAdjustments(root, username, message = '') {
  try {
    const [{ adjustments, can_approve: canApprove }, { versions }] = await Promise.all([request(BASE), request('/api/internal/products/versions')]);
    root.innerHTML = `<div class="page-heading"><h1>Beitragsanpassung</h1>
      <p>Je Vertrag ab dem ersten Versicherungsjahr am oder nach dem Stichtag. Die Vorschau ändert keinen Vertrag.</p></div>
      <p role="status" aria-live="polite"></p>
      <section class="detail-panel"><h2>Neue Vorschau</h2>${previewForm(versions, today())}</section>
      <section class="detail-panel"><h2>Anpassungen</h2>${adjustments.map((item) => adjustmentCard(item, username, canApprove)).join('')
        || '<p>Noch keine Beitragsanpassung.</p>'}</section>`;
    const status = root.querySelector('[role="status"]');
    status.textContent = message;
    root.querySelectorAll('[data-contracts]').forEach((button) => button.addEventListener('click', async () => {
      const card = button.closest('[data-id]');
      try {
        card.querySelector('[data-contract-list]').innerHTML = contractList((await request(`${BASE}/${card.dataset.id}`)).adjustment);
      } catch (error) { status.textContent = error.message; }
    }));
    root.querySelectorAll('form[data-adjustment]').forEach((form) => form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const button = form.querySelector('button'), action = form.dataset.adjustment;
      button.disabled = true;
      try {
        await submitAdjustment(request, action, form.closest('[data-id]')?.dataset.id, new FormData(form));
        await mountPremiumAdjustments(root, username, messages[action]);
      } catch (error) {
        status.textContent = error.message;
        button.disabled = false;
      }
      window.scrollTo(0, 0);
    }));
  } catch (error) {
    root.innerHTML = '<div class="notice"></div>';
    root.firstChild.textContent = error.message;
  }
}
