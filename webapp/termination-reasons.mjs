const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export function reasonSelect(productVersion, kind) {
  const options = productVersion?.termination_reasons?.[kind] || [];
  return `<label>Begründung <select name="reason" required>
    <option value="">Bitte auswählen</option>
    ${options.map((option) => `<option value="${escapeHtml(option.code)}">${escapeHtml(option.label)}</option>`).join('')}
  </select></label>`;
}
