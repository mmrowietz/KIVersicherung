/** Kündigung durch den Versicherer: Vorschläge des Tageslaufs und Erfassung je Vertrag. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const day = (value) => `<label>Wirksam ab <input name="effective_at" type="date" value="${escapeHtml(value)}" min="${escapeHtml(value)}" required></label>`;

/** Ein Rücktritt wirkt immer ab Vertragsbeginn, sein Tag ist deshalb nicht wählbar. */
const decision = (event) => `<input type="hidden" name="reason" value="${escapeHtml(event.code)}">${event.retroactive
  ? `<input type="hidden" name="effective_at" value="${escapeHtml(event.earliest)}"><p>Der Vertrag gilt dann ab Beginn am ${escapeHtml(event.earliest)} als nicht geschlossen. Für die Zeit bis dahin wird kein Beitrag verlangt.</p>
      <button class="primary-button">Vom Vertrag zurücktreten</button>`
  : `${day(event.earliest)}
      <button class="primary-button">Vertrag kündigen</button>`}</form>`;

export function proposalList(proposals) {
  if (!proposals.length) return '';
  return `<h2>Kündigungs- und Rücktrittsvorschläge</h2>
    <p>Diese Verträge sind nach der letzten Mahnung weiter im Zahlungsverzug. Ist der erste Beitrag offen, ist nur ein Rücktritt möglich. Es wird nichts automatisch beendet.</p>
    ${proposals.map((p) => `<article class="application-card">
      <h3>${escapeHtml(p.customer_name)} · Police ${escapeHtml(p.policy_id)}</h3>
      <p><strong>${escapeHtml(p.label)}</strong></p>
      <p>Überfällig: ${escapeHtml(p.overdue)} ${escapeHtml(p.currency)} · Vorgeschlagen am ${escapeHtml(p.proposed_at)}</p>
      <form class="application-form" data-insurer-action="cancel" data-policy="${escapeHtml(p.policy_id)}">
        ${decision(p)}
      <form class="application-form" data-insurer-action="reject" data-policy="${escapeHtml(p.policy_id)}">
        <label>Begründung <input name="reason" required maxlength="200"></label>
        <button class="primary-button">Vorschlag ablehnen</button></form></article>`).join('')}`;
}

export function insurerForms(options) {
  return options.map((option) => option.allowed ? `
    <form class="application-form" data-insurer-action="cancel"><h4>${escapeHtml(option.label)}</h4>
      ${decision(option)}`
    : `<p><strong>${escapeHtml(option.label)}:</strong> ${escapeHtml(option.message)}</p>`).join('')
    || '<p>Für dieses Produkt ist keine Kündigung durch den Versicherer vorgesehen.</p>';
}

export function submitInsurer(request, policyId, action, form) {
  const base = '/api/policies/' + policyId, reason = form.get('reason');
  return action === 'reject' ? request(base + '/termination-proposal/reject', { reason })
    : request(base + '/insurer-cancellation', { reason, effective_at: form.get('effective_at') });
}
