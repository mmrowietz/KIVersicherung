/** Bedingungen einer Produktversion, auf der Produktseite und zum Vertrag. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const list = (texts) => `<ul>${texts.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul>`;

/** `level` ist die Ebene der Zwischenüberschriften. */
export function conditionsView(conditions, level = 3) {
  const heading = (text) => `<h${level}>${escapeHtml(text)}</h${level}>`;
  return `<div class="conditions" data-element="public.product.conditions">${conditions.coverages.map((item) => heading(item.title) + list(item.paragraphs)).join('')}
    ${conditions.exclusions.length ? heading('Für alle Leistungen nicht versichert') + list(conditions.exclusions) : ''}
    ${heading('Vertrag')}${list(conditions.general)}</div>`;
}

export const contractConditions = (conditions) =>
  `<p>Tarif ${escapeHtml(conditions.version)} am ${escapeHtml(conditions.effective_at)}</p>${conditionsView(conditions, 4)}`;
