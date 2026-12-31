/** KI-Wege: Die Rolle legal gibt externe Anbieter befristet für interne Angaben frei und widerruft Freigaben. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText, momentOf } from '../shared/dates.mjs';

const API = '/api/internal/legal/ai-paths';
const shift = (day, days) => new Date(Date.parse(`${day}T00:00:00Z`) + days * 86400000).toISOString().slice(0, 10);

export const pathOverview = () => '<section class="detail-panel"><h2>KI-Wege</h2><p>Welche externen Anbieter dürfen interne Angaben erhalten?</p><p><a href="#/legal/ki-wege">Wege prüfen und freigeben</a></p></section>';

function forms(path, { today, longest }) {
  const text = (label, name) => `<label>${label} <textarea name="${name}" rows="2" maxlength="500" required></textarea></label>`;
  const release = `<form class="application-form" data-path="${escapeHtml(path.id)}" data-action="release">${text('Vertrag, mit Datum und Fundstelle', 'contract')}${text('Aufbewahrung beim Anbieter', 'retention')}
    <label>Gültig bis <input type="date" name="valid_until" min="${shift(today, 1)}" max="${shift(today, longest)}" required></label>
    <label class="check"><input type="checkbox" name="no_training" required> Der Anbieter trainiert nicht mit unseren Daten. Das ist im Konto oder Vertrag geprüft.</label>${text('Begründung', 'reason')}
    <button class="primary-button">Für interne Angaben freigeben</button></form>`;
  if (path.state.id !== 'released') return release;
  return `<form class="application-form" data-path="${escapeHtml(path.id)}" data-action="revoke">${text('Begründung', 'reason')}<button class="filter">Freigabe widerrufen</button></form><details><summary>Neu prüfen und verlängern</summary>${release}</details>`;
}

export function pathCard(path, data) {
  const { review } = path;
  return `<section class="detail-panel"><h2>${escapeHtml(path.name)} <span class="badge">${escapeHtml(path.state.label)}</span></h2>
    <dl class="legal-facts"><dt>Region</dt><dd>${escapeHtml(path.region)}</dd><dt>Aufbewahrung laut Anbieter</dt><dd>${escapeHtml(path.retention)}</dd>${path.state.id === 'released' ? `<dt>Gültig bis</dt><dd>${escapeHtml(dayText(review.valid_until))}</dd>
      <dt>Geprüfter Vertrag</dt><dd>${escapeHtml(review.contract)}</dd><dt>Geprüfte Aufbewahrung</dt><dd>${escapeHtml(review.retention)}</dd>` : ''}</dl>
    <h3>Offene Fragen und Einschränkungen</h3><ul>${path.notes.map((note) => `<li>${escapeHtml(note)}</li>`).join('')}</ul>${data.can_decide ? forms(path, data) : ''}</section>`;
}

export function pathsPage(data) {
  const rows = data.history.map((item) => `<tr>${[momentOf(item.recorded_at), item.actor, data.names[item.path] ?? item.path, item.outcome === 'released' ? `Freigegeben bis ${dayText(item.valid_until)}` : 'Widerrufen', item.reason]
    .map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`).join('');
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>KI-Wege</h1><p>Welche externen Anbieter dürfen interne Angaben ohne Personenbezug erhalten?</p></div>
    <p role="status" aria-live="polite" data-message></p>
    <section class="detail-panel"><p>Veröffentlichte und erfundene Texte brauchen keine Freigabe. Kundendaten und Gesundheitsdaten lassen sich hier nicht freigeben. Auch über einen freigegebenen Weg arbeitet ein Modell erst, wenn es für die Anwendung gemessen und ihr zugeordnet ist.</p>
      <p class="panel-copy">Angaben der Anbieter geprüft am ${escapeHtml(dayText(data.checked))}. Eine Freigabe gilt höchstens ${Number(data.longest)} Tage und endet von selbst.${data.can_decide ? '' : ' Freigeben kann nur die Rolle legal.'}</p></section>
    ${data.paths.map((path) => pathCard(path, data)).join('')}
    <section class="detail-panel"><h2>Verlauf</h2>${rows ? `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Verlauf der Freigaben"><table><thead><tr><th>Zeitpunkt</th><th>Von</th><th>Weg</th><th>Ergebnis</th><th>Begründung</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<p>Noch keine Prüfung.</p>'}</section>`;
}

function show(root, data, message = '') {
  root.innerHTML = pathsPage(data);
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  root.querySelectorAll('[data-path]').forEach((form) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { path, action } = form.dataset, button = form.querySelector('button'), values = Object.fromEntries(new FormData(form));
    if (action === 'release') values.no_training = values.no_training === 'on';
    button.disabled = true;
    try { show(root, await request(`${API}/${path}/${action}`, values), action === 'release' ? 'Weg freigegeben.' : 'Freigabe widerrufen.'); } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  }));
}

export async function mountPaths(root, setTitle) {
  const data = await request(API);
  if (!root.isConnected) return;
  show(root, data);
  setTitle('KI-Wege');
}
