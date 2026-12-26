/** Tarifwechsel: Vergleich zu einem Datum und Bestätigung je Tarif. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const labels = { accepted: 'Wechsel verbindlich erfassen', rejected: 'Wechsel beantragen und Ablehnung festhalten' };

export function compareForm(today) {
  return `
    <form data-element="portal.policy.tariff_compare_form" class="application-form" data-tariff="compare">
      <label>Wechsel wirksam ab <input name="effective_at" type="date" value="${escapeHtml(today)}" min="${escapeHtml(today)}" required></label>
      <button class="primary-button">Tarife vergleichen</button></form>
    <div data-tariff-options></div>`;
}

function option(item, current) {
  return `<section><h4>Tarif ${escapeHtml(item.version)}</h4>
    ${item.premium ? `<p>Jahresbeitrag: ${escapeHtml(item.premium)} ${escapeHtml(current.currency)} statt bisher ${escapeHtml(current.premium)} ${escapeHtml(current.currency)}</p>` : ''}
    ${item.outcome === 'unavailable' ? '' : item.differences.length
    ? `<p>Unterschiede bei den Leistungen:</p><ul>${item.differences.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul>`
    : '<p>Die Leistungen sind gleich.</p>'}
    ${item.outcome === 'accepted' ? '' : `<p>Der Wechsel ist nicht möglich: ${escapeHtml(item.decision_reason)}</p>`}
    ${labels[item.outcome] ? `<form data-element="portal.policy.tariff_change_form" class="application-form" data-tariff="change">
      <input type="hidden" name="version" value="${escapeHtml(item.version)}">
      <input type="hidden" name="effective_at" value="${escapeHtml(current.effective_at)}">
      <input type="hidden" name="expected_premium" value="${escapeHtml(item.premium)}">
      <label>Begründung (optional) <input name="reason" maxlength="200"></label>
      <button class="primary-button">${labels[item.outcome]}</button></form>` : ''}</section>`;
}

export function comparison(tariff) {
  const rejected = tariff.requests.filter((r) => r.outcome === 'rejected');
  return `<p>Tarif am ${escapeHtml(tariff.effective_at)}: ${escapeHtml(tariff.version)} · ${escapeHtml(tariff.premium)} ${escapeHtml(tariff.currency)} / Jahr</p>
    ${tariff.options.map((item) => option(item, tariff)).join('') || '<p>Für diesen Tarif ist kein Wechsel vorgesehen.</p>'}
    ${rejected.length ? `<p>Abgelehnte Anfragen:</p><ul>${rejected.map((r) =>
    `<li>${escapeHtml(r.effective_at)} · ${escapeHtml(r.tariff_version)} · ${escapeHtml(r.decision_reason)}</li>`).join('')}</ul>` : ''}`;
}

export async function loadComparison(request, policyId, effectiveAt) {
  const query = new URLSearchParams({ effective_at: effectiveAt });
  return comparison((await request(`/api/policies/${policyId}/tariff?${query}`)).tariff);
}

export function submitTariff(request, policyId, form) {
  return request(`/api/policies/${policyId}/tariff`, { version: form.get('version'), effective_at: form.get('effective_at'),
    expected_premium: form.get('expected_premium') || null, reason: form.get('reason') || null });
}
