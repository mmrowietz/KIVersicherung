/** Stufen der Gutachten zur Automatisierung für Seiten beider Arbeitsbereiche. */
import { escapeHtml, request } from './claims.mjs';

export const levelBadge = (level) => `<span class="badge opinion-level-${escapeHtml(level.id)}" title="${escapeHtml(level.description || '')}">${escapeHtml(level.label)}</span>`;
export const opinionHref = (code) => `/intern#/legal/gutachten/${encodeURIComponent(code)}`;

/** Übersicht für den technischen Arbeitsplatz. Ohne Antwort bleibt die Seite nutzbar. */
export const loadOpinions = () => request('/api/technical/opinions').catch(() => null);

/** Gutachten und Stufe eines Vorgangs, sonst ``null``. */
export function ratingOf(data, code) {
  const opinion = data?.opinions.find((item) => item.events.some((event) => event.code === code));
  return opinion ? { opinion, level: opinion.events.find((event) => event.code === code).level } : null;
}

export function ratingText(data, code) {
  const found = ratingOf(data, code);
  if (!found) return data ? 'Keinem Gutachten zugeordnet' : 'Derzeit nicht abrufbar';
  const { opinion, level } = found;
  return `${level ? `${levelBadge(level)} ` : ''}<a href="${opinionHref(opinion.code)}">${escapeHtml(`${opinion.code} ${opinion.title}`)}</a>, ${escapeHtml(opinion.state.label)}`;
}

/** Ob jeder Vorgang durch ein freigegebenes Gutachten eingestuft ist. Dann geht es der vorläufigen Einschätzung vor. */
export const settled = (data, codes) => codes.length > 0 && codes.every((code) => { const found = ratingOf(data, code); return found?.level && found.opinion.state.id === 'released'; });
