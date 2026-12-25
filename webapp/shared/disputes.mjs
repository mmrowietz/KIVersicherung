/** Gemeinsame Bausteine für Einsprüche im Kundenportal und in der internen Steuerung. */
import { escapeHtml } from './claims.mjs';

/** In diesen Zuständen läuft die Frist und der Schutz gilt. */
export const isActive = (item) => ['open', 'waiting'].includes(item.state);

export const decisionText = (decision) => decision.label + (decision.day ? `, vom ${decision.day}` : '');

/** Auswahl nach Art der Entscheidung gruppiert, in der gelieferten Reihenfolge. */
export function decisionOptions(decisions) {
  const groups = Map.groupBy ? Map.groupBy(decisions, (item) => item.kind_label)
    : decisions.reduce((all, item) => all.set(item.kind_label, [...(all.get(item.kind_label) || []), item]), new Map());
  return '<option value="">Bitte wählen</option>' + [...groups].map(([label, items]) => `<optgroup label="${escapeHtml(label)}">${items.map((item) =>
    `<option value="${escapeHtml(item.id)}">${escapeHtml(decisionText(item))}</option>`).join('')}</optgroup>`).join('');
}

export const contentField = (label, rows = 5) => `<label>${label} <textarea name="content" rows="${rows}" maxlength="4000" required></textarea></label>`;
