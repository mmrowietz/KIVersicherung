/** Interner Quartalsbericht: Fassungen, Kennzahlen je Sparte, Selbstprüfung, Freigabe und Download. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { momentOf } from '../shared/dates.mjs';

const BASE = '/api/internal/reports';
const count = (value) => Number(value).toLocaleString('de-DE');
const person = (name) => name === 'system' ? 'Tageslauf' : name;
const list = (items) => `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`;

/** Beträge kommen in Cent. */
export const valueText = (value, unit) => unit === 'count' ? count(value) : (value / 100).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' });

export function versionList(reports, selected) {
  if (!reports.length) return '<p>Es gibt noch keinen Bericht. Der erste entsteht nach dem Ende eines Quartals, in dem es einen Vertrag gab.</p>';
  return `<ul>${reports.map((item) => `<li><a href="#/reports/${item.id}"${item.id === selected ? ' aria-current="true"' : ''}>${escapeHtml(item.label)}, Fassung ${item.version}</a>
    <span class="badge">${escapeHtml(item.state_label)}</span></li>`).join('')}</ul>`;
}

export function createForm(quarters) {
  return quarters.length ? `<details><summary>Neue Fassung erstellen</summary><p>Sie berücksichtigt alles, was bis jetzt erfasst ist. Frühere Fassungen bleiben erhalten.</p>
    <form class="application-form" data-report="create"><label>Quartal <select name="quarter" required>${quarters.map((item) => `<option value="${escapeHtml(item.code)}">${escapeHtml(item.label)}</option>`).join('')}</select></label>
      <button class="filter">Entwurf erstellen</button></form></details>` : '';
}

/** Summe je Kennzahl, bei mehreren Sparten mit einer Zeile je Sparte. */
export function sectionTable(report, section) {
  const { lines, figures } = report.content, split = Object.keys(lines).length > 1;
  const cells = (row) => `<td>${escapeHtml(valueText(row.value, row.unit))}</td><td>${escapeHtml(valueText(row.previous, row.unit))}</td>`;
  const rows = report.totals.filter((row) => row.section === section).map((total) => `<tr><th scope="row">${escapeHtml(total.label)}<br><small>${escapeHtml(report.meanings[total.code])}</small></th>
    ${split ? '<td>Gesamt</td>' : ''}${cells(total)}</tr>${split ? figures.filter((row) => row.code === total.code && (row.value || row.previous)).map((row) => `<tr><td></td><td>${escapeHtml(lines[row.product])}</td>${cells(row)}</tr>`).join('') : ''}`);
  return `<h3>${escapeHtml(report.sections[section])}</h3><div class="db-scroll"><table><thead><tr><th>Kennzahl</th>${split ? '<th>Sparte</th>' : ''}<th>Quartal</th><th>Vorquartal</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}

function changeTable(items, lines, first, second) {
  return `<div class="db-scroll"><table><thead><tr><th>Kennzahl</th><th>Sparte</th><th>${first}</th><th>${second}</th></tr></thead><tbody>${items.map((item) => `<tr><th scope="row">${escapeHtml(item.label)}</th>
    <td>${escapeHtml(lines[item.product] ?? item.product)}</td><td>${escapeHtml(valueText(item.reported ?? item.stored, item.unit))}</td><td>${escapeHtml(valueText(item.now, item.unit))}${
    item.previous_changed ? '<br><small>Auch das Vorquartal hat sich geändert.</small>' : ''}</td></tr>`).join('')}</tbody></table></div>`;
}

export function checkResult(check, lines) {
  const proof = check.intact && check.reproduced ? 'Die Fassung ist unverändert. Die Nachrechnung mit ihrem Kenntnisstand ergibt dieselben Zahlen.'
    : check.intact ? 'Die Nachrechnung mit dem Kenntnisstand der Fassung ergibt andere Zahlen. Bitte die Ursache klären und die Fassung nicht verwenden.'
      : 'Die Prüfsumme passt nicht zum Inhalt. Bitte die Ursache klären und die Fassung nicht verwenden.';
  return `<p><strong>${proof}</strong></p>${check.deviations.length ? changeTable(check.deviations, lines, 'Fassung', 'Nachrechnung') : ''}
    ${check.changes.length ? `<p>Seitdem kamen Buchungen für dieses oder das vorige Quartal hinzu. Eine neue Fassung würde diese Zahlen ändern:</p>${changeTable(check.changes, lines, 'Fassung', 'Heute')}`
    : '<p>Auch mit dem heutigen Kenntnisstand ändert sich keine Zahl.</p>'}`;
}

export function decisionPanel(report, canDecide) {
  if (report.outcome) return `<p>${escapeHtml(`${report.outcome === 'approved' ? 'Freigegeben' : 'Zurückgegeben'} am ${momentOf(report.decided_at)} von ${report.decided_by}${report.reason ? `: ${report.reason}` : ''}`)}</p>`;
  if (!report.latest) return '<p>Zu diesem Quartal gibt es eine neuere Fassung. Diese lässt sich nicht mehr freigeben.</p>';
  if (!canDecide) return '<p>Über den Entwurf entscheidet die Geschäftsleitung (Rolle management).</p>';
  return `<form class="application-form" data-report="approve"><p>Mit der Freigabe bestätigen Sie, dass Sie die Zahlen und offenen Punkte gesehen haben. Der Bericht bleibt intern.</p><button class="primary-button">Bericht freigeben</button></form>
    <form class="application-form" data-report="return"><label>Begründung <textarea name="reason" rows="2" maxlength="500" required></textarea></label><button class="filter">Zurückgeben</button></form>`;
}

export function reportView(report, canDecide) {
  const { content } = report;
  return `<section class="detail-panel"><h2>${escapeHtml(report.label)}, Fassung ${report.version} <span class="badge">${escapeHtml(report.state_label)}</span></h2>
      <p>${escapeHtml(`Kenntnisstand ${momentOf(report.known_at)} · erstellt von ${person(report.recorded_by)} · Regel ${report.ruleset}`)}</p>
      <h3>Offene Punkte</h3>${content.open_points.length ? list(content.open_points) : '<p>Keine offenen Punkte.</p>'}
      <h3>Entscheidung</h3>${decisionPanel(report, canDecide)}
      <p><a class="filter" href="${BASE}/${report.id}/csv" download>Als CSV herunterladen</a></p></section>
    <section class="detail-panel"><h2>Kennzahlen</h2>${Object.keys(report.sections).map((section) => sectionTable(report, section)).join('')}</section>
    <section class="detail-panel"><h2>Nachträgliche Änderungen am Vorquartal</h2>${content.corrections.length ? changeTable(content.corrections, content.lines, 'Damals berichtet', 'Kenntnisstand dieser Fassung')
    : `<p>${content.compared_with ? 'Keine Zahl des vorigen Berichts hat sich geändert.' : 'Zum Vorquartal gibt es keinen Bericht zum Vergleichen.'}</p>`}</section>
    <section class="detail-panel"><h2>Prüfungen</h2><ul>${content.checks.map((item) => `<li><strong>${item.passed ? 'Bestanden' : 'Nicht bestanden'}:</strong> ${escapeHtml(item.label)}</li>`).join('')}</ul>
      <form data-report="check"><button class="filter">Bericht nachrechnen</button></form><div data-check aria-live="polite"></div>
      <h3>Was fehlt</h3>${list(content.limits)}<p><small>Prüfsumme (SHA-256): <code>${escapeHtml(report.content_sha256)}</code></small></p></section>`;
}

export function reportRequest(action, id, values) {
  if (action === 'create') return [BASE, { quarter: values.get('quarter') }];
  return [`${BASE}/${Number(id)}/${action}`, action === 'return' ? { reason: values.get('reason')?.trim() ?? '' } : {}];
}

const messages = { create: 'Entwurf erstellt.', approve: 'Bericht freigegeben.', return: 'Bericht zurückgegeben. Nach der Klärung lässt sich eine neue Fassung erstellen.' };

export async function mountReports(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Quartalsberichte</h1><p>Bestand, Beiträge, Schäden, Zahlungen und Reserven eines Quartals.</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  let current = Number(id) || null, lines = {};
  const load = async () => {
    const { reports, quarters } = await request(BASE);
    current ??= reports[0]?.id ?? null;
    const answer = current && await request(`${BASE}/${current}`);
    lines = answer ? answer.report.content.lines : {};
    content.innerHTML = `<section class="detail-panel"><h2>Fassungen</h2>${versionList(reports, current)}${createForm(quarters)}</section>${answer ? reportView(answer.report, answer.can_decide) : ''}`;
  };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const action = event.target.dataset.report, button = event.target.querySelector('button');
    button.disabled = true;
    try {
      if (action === 'check') {
        content.querySelector('[data-check]').innerHTML = checkResult((await request(`${BASE}/${current}/check`)).check, lines);
        button.disabled = false;
        return;
      }
      const answer = await request(...reportRequest(action, current, new FormData(event.target)));
      if (action === 'create') {
        current = answer.report.id;
        history.replaceState(null, '', `#/reports/${current}`);
      }
      await load();
      status.textContent = messages[action];
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
