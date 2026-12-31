/** KI-Freigaben: Die zuständige Rolle gibt gemessene Modelle je Anwendung frei und widerruft Freigaben. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { momentOf } from '../shared/dates.mjs';
import { caseText, limitText, measurementText, releaseBadge, table } from '../shared/model-measurements.mjs';

const API = '/api/internal/legal/ai-releases';

export const releaseOverview = () => '<section class="detail-panel"><h2>KI-Freigaben</h2><p>Welches Modell darf für welche Anwendung arbeiten?</p><p><a href="#/legal/ki-freigaben">Modelle prüfen und freigeben</a></p></section>';

function decisionForm(application, item) {
  const outcome = item.state.id === 'released' ? 'revoked' : item.releasable ? 'released' : '';
  if (!outcome) return item.newest && item.newest.id !== item.finished?.id ? '<p>Erst nach Abschluss der offenen Messung lässt sich entscheiden.</p>' : '';
  return `<form class="application-form" data-release="${escapeHtml(JSON.stringify({ application: application.id, path: item.path, model: item.model, outcome, measurement: item.finished?.id ?? null }))}">
    <label>Begründung <textarea name="reason" rows="2" maxlength="500" required></textarea></label><button class="${outcome === 'released' ? 'primary-button' : 'filter'}">${outcome === 'released' ? 'Modell freigeben' : 'Freigabe widerrufen'}</button></form>`;
}

export function releaseCard(application, item, allowed) {
  const former = item.newest ? '' : '<p>Auf der heutigen Grundlage nicht gemessen.</p>';
  return `<article class="legal-decision"><h3>${escapeHtml(item.model)} ${releaseBadge(item.state)}</h3><p class="panel-copy">${escapeHtml(item.path_name)}${item.configured ? '' : ', nicht mehr eingerichtet'}</p>${
    item.newest ? measurementText(item.newest) : former}${item.count > 1 ? `<p><strong>${Number(item.count)} Messungen auf derselben Grundlage.</strong> Wiederholtes Messen kann ein zufällig gutes Ergebnis liefern.</p>` : ''}${
    allowed ? decisionForm(application, item) : ''}</article>`;
}

export function releasePage({ applications, limits, history, names }) {
  const rows = history.map((item) => `<tr>${[momentOf(item.recorded_at), item.actor, names[item.application] ?? item.application, `${item.model} (${names[item.path] ?? item.path})`,
    item.outcome === 'released' ? 'Freigegeben' : 'Widerrufen', item.reason].map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`);
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>KI-Freigaben</h1><p>Welches Modell darf für welche Anwendung arbeiten?</p></div>
    <p role="status" aria-live="polite" data-message></p>
    <section class="detail-panel"><p>Bestanden ist eine Messung mit ${limitText(limits)}. Neue Regeln, neue Fälle oder eine nicht bestandene Messung beenden eine Freigabe von selbst.</p>
      <p class="panel-copy">Messen und zuordnen kann die Rolle technical unter <a href="/technik#/ai-models">KI-Modelle</a>. Interne Angaben brauchen bei externen Modellen zusätzlich einen freigegebenen <a href="#/legal/ki-wege">KI-Weg</a>.</p></section>
    ${applications.map((application) => `<section class="detail-panel"><h2>${escapeHtml(application.name)}</h2><p class="panel-copy">Daten: ${escapeHtml(application.data_class)}. Freigabe durch die Rolle ${escapeHtml(application.release_role)}.</p>${caseText(application)}${
      application.models.map((item) => releaseCard(application, item, application.can_decide)).join('') || '<p>Noch kein Modell gemessen.</p>'}</section>`).join('')}
    <section class="detail-panel"><h2>Verlauf</h2>${rows.length ? table('Verlauf der Freigaben', ['Zeitpunkt', 'Von', 'Anwendung', 'Modell', 'Ergebnis', 'Begründung'], rows) : '<p>Noch keine Entscheidung.</p>'}</section>`;
}

function show(root, data, message = '') {
  root.innerHTML = releasePage(data);
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  root.querySelectorAll('[data-release]').forEach((form) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button'), chosen = JSON.parse(form.dataset.release);
    button.disabled = true;
    try {
      show(root, await request(API, { ...chosen, reason: new FormData(form).get('reason') }), chosen.outcome === 'released' ? 'Modell freigegeben. Die Technik kann es jetzt zuordnen.' : 'Freigabe widerrufen.');
    } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  }));
}

export async function mountReleases(root, setTitle) {
  const data = await request(API);
  if (!root.isConnected) return;
  show(root, data);
  setTitle('KI-Freigaben');
}
