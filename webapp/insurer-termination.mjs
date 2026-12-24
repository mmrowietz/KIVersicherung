/** Kündigung durch den Versicherer: Vorschläge des Tageslaufs und Erfassung je Vertrag. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const day = (value) => `<label>Wirksam ab <input name="effective_at" type="date" value="${escapeHtml(value)}" min="${escapeHtml(value)}" required></label>`;

export function proposalList(proposals) {
  if (!proposals.length) return '';
  return `<h2>Kündigungsvorschläge</h2>
    <p>Diese Verträge sind nach der letzten Mahnung weiter im Zahlungsverzug. Es wird nichts automatisch gekündigt.</p>
    ${proposals.map((p) => `<article class="application-card">
      <h3>${escapeHtml(p.customer_name)} · Police ${escapeHtml(p.policy_id)}</h3>
      <p>Überfällig: ${escapeHtml(p.overdue)} ${escapeHtml(p.currency)} · Vorgeschlagen am ${escapeHtml(p.proposed_at)}</p>
      <form class="application-form" data-insurer-action="cancel" data-policy="${escapeHtml(p.policy_id)}">
        <input type="hidden" name="reason" value="payment_default">${day(p.earliest)}
        <button class="primary-button">Vertrag kündigen</button></form>
      <form class="application-form" data-insurer-action="reject" data-policy="${escapeHtml(p.policy_id)}">
        <label>Begründung <input name="reason" required maxlength="200"></label>
        <button class="primary-button">Vorschlag ablehnen</button></form></article>`).join('')}`;
}

export function insurerForms(options) {
  return options.map((option) => option.allowed ? `
    <form class="application-form" data-insurer-action="cancel"><h4>${escapeHtml(option.label)}</h4>
      <input type="hidden" name="reason" value="${escapeHtml(option.code)}">${day(option.earliest)}
      <button class="primary-button">Vertrag kündigen</button></form>`
    : `<p><strong>${escapeHtml(option.label)}:</strong> ${escapeHtml(option.message)}</p>`).join('')
    || '<p>Für dieses Produkt ist keine Kündigung durch den Versicherer vorgesehen.</p>';
}

export function submitInsurer(request, policyId, action, form) {
  const base = '/api/policies/' + policyId, reason = form.get('reason');
  return action === 'reject' ? request(base + '/termination-proposal/reject', { reason })
    : request(base + '/insurer-cancellation', { reason, effective_at: form.get('effective_at') });
}
