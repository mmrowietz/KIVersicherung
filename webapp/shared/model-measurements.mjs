/** Messungen von Sprachmodellen: Prüffälle, Vergleich mit Frontier-Modellen und Kosten. */
import { escapeHtml } from './claims.mjs';
import { dayOf } from './dates.mjs';

const day = (value) => escapeHtml(dayOf(value));
// Abrunden, damit knapp verfehlte Schwellen nicht wie erreicht aussehen.
const percent = (value) => `${(Math.floor(Number(value) * 1000 + 1e-6) / 10).toLocaleString('de-DE')} %`;
const seconds = (value) => `${(Number(value) / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} s`;
export const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${label}"><table><thead><tr>${
  head.map((title) => `<th>${title}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
export const dollars = (value) => `${Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
export const reference = (kind) => (kind === 'reference' ? ' <span class="panel-copy">Externes Modell</span>' : '');

const RESULT_BADGES = { passed: 'done', failed: 'failed', interrupted: 'failed', running: 'waiting' };
const RELEASE_BADGES = { released: 'done', none: 'waiting', outdated: 'failed', revoked: 'failed' };
export const releaseBadge = ({ id, label }) => `<span class="badge legal-agent-${RELEASE_BADGES[id]}">${escapeHtml(label)}</span>`;
export const limitText = (limits) => `mindestens ${percent(limits.correct)} richtig, ${percent(limits.usable)} verwertbar nach höchstens zwei Versuchen, ${percent(limits.careful)} der heiklen Fälle richtig und keine erfundene Angabe`;

/** Fallbestand einer Anwendung. Wenige Fälle tragen kein Urteil über die Qualität, das steht ausdrücklich da. */
export function caseText({ cases, unchecked, basis }) {
  const few = cases < 20 ? ` <strong>Nur ${Number(cases)} Fälle: Das belegt wenig.</strong> Mehr Fälle entstehen, wenn Modelle Modelle prüfen und die Rolle legal den Lauf übernimmt.` : '';
  return `<p class="panel-copy">Fallbestand ${escapeHtml(basis.cases)}: ${Number(cases)} Fälle${unchecked ? `, davon ${Number(unchecked)} ohne Prüfung durch eine Person` : ''}. Regeln ${escapeHtml(basis.ruleset)} und ${escapeHtml(basis.rules)}.${few}</p>`;
}

/** Kennzahlen einer Messung mit ihren Abweichungen. */
export function measurementText(item) {
  const { figures } = item, name = (value) => escapeHtml(value === null ? 'nichts Verwertbares' : value || 'keine Aussage');
  const head = `<p><span class="badge legal-agent-${RESULT_BADGES[item.result]}">${escapeHtml(item.result_label)}</span> <span class="panel-copy">Messung ${Number(item.id)}, ${day(item.recorded_at)}</span></p>`;
  if (!figures.cases) return `${head}<p>${Number(item.answered)} von ${Number(item.planned)} Fällen beantwortet.${item.detail ? ` ${escapeHtml(item.detail)}` : ''}</p>`;
  const wrong = figures.wrong.map((entry) => `<li>${escapeHtml(entry.id)}: erwartet ${name(entry.expected)}, erhalten ${name(entry.result)}</li>`).join('');
  return `${head}<p>${percent(figures.correct)} richtig · ${percent(figures.usable)} verwertbar, beim ersten Versuch ${percent(figures.first)} · ${percent(figures.careful)} der heiklen Fälle richtig · ${
    figures.invented ? `erfundene Angaben: ${Number(figures.invented)}` : 'keine erfundene Angabe'} · ${Number(figures.cases)} Fälle${figures.unchecked ? `, davon ${Number(figures.unchecked)} ungeprüft` : ''} · ${seconds(figures.milliseconds / figures.cases)} je Fall${
    figures.cost_usd === undefined ? '' : ` · ${dollars(figures.cost_usd)}`}</p>${wrong ? `<details><summary>Abweichungen (${figures.wrong.length})</summary><ul class="legal-cited">${wrong}</ul></details>` : ''}`;
}

function modelRow(item) {
  return `<article class="legal-decision"><h4>${escapeHtml(item.model)} ${releaseBadge(item.state)}</h4><p class="panel-copy">${escapeHtml(item.path_name)}${item.configured ? '' : ', nicht mehr eingerichtet'}</p>${measurementText(item.newest)}${
    item.finished && item.finished.id !== item.newest.id ? `<p class="panel-copy">Letzte abgeschlossene Messung: ${escapeHtml(item.finished.result_label)}, ${day(item.finished.recorded_at)}</p>` : ''}</article>`;
}

/** Messungen je Anwendung mit dem Formular zum Start. */
export function measurementSection({ applications, limits, busy, choices }) {
  const option = (item) => `<option value="${escapeHtml(JSON.stringify([item.path, item.model]))}"${item.obstacle ? ' disabled' : ''}>${escapeHtml(`${item.model} (${item.path_name})${item.obstacle ? ', gesperrt' : ''}`)}</option>`;
  const blocked = [...new Set(choices.map((item) => item.obstacle).filter(Boolean))];
  return `<section class="detail-panel"><h2>Messungen</h2><p class="panel-copy">Bestanden ist eine Messung mit ${limitText(limits)}. Danach entscheidet die Rolle legal unter <a href="/intern#/legal/ki-freigaben">KI-Freigaben</a>.
      Die Prüffälle sind erfunden. Sie messen Texttreue und den Umgang mit Lücken, kein juristisches Fachwissen.</p>
    <form class="application-form" data-measurement><label>Anwendung <select name="application">${applications.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)}</option>`).join('')}</select></label>
      <label>Modell <select name="choice" required><option value="">Bitte wählen</option>${choices.map(option).join('')}</select></label>
      <label>Kostengrenze in US-Dollar <input name="max_cost" type="number" min="0" max="1000" step="0.01" value="0" required></label>
      <button type="submit" class="primary-button"${busy ? ' disabled' : ''}>${busy ? 'Messung läuft' : 'Messen'}</button></form>
    <p class="panel-copy">Das eigene Modell kostet nichts, externe brauchen eine Grenze über 0. Eine unterbrochene Messung geht mit dem nächsten Start weiter.</p>${
    blocked.length ? `<details><summary>Warum sind Modelle gesperrt?</summary><ul>${blocked.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul></details>` : ''}
    ${applications.map((item) => { const measured = item.models.filter((model) => model.newest);
    return `<h3>${escapeHtml(item.name)}</h3>${caseText(item)}${measured.map(modelRow).join('') || '<p>Noch keine Messung auf dieser Grundlage.</p>'}${
      item.former ? `<p class="panel-copy">${Number(item.former)} Messungen auf früherer Grundlage gelten nicht mehr.</p>` : ''}`; }).join('')}</section>`;
}

/** Abstand zum Maßstab an denselben Fällen. Nur belegte Unterschiede heißen besser oder schlechter. */
function gapText({ yardstick, gap }) {
  if (yardstick) return '<strong>Maßstab</strong>';
  if (!gap) return 'Noch kein Maßstab gemessen';
  const verdict = !gap.clear ? 'Kein belegter Unterschied' : gap.better > gap.worse ? 'Belegbar besser' : 'Belegbar schlechter';
  return `${verdict}<br><span class="panel-copy">${Number(gap.better)} Fälle nur hier richtig, ${Number(gap.worse)} nur beim Maßstab</span>`;
}

function benchmarkTable(label, rows, extra) {
  if (!rows.length) return '<p>Noch kein Modell gemessen.</p>';
  return table(label, ['Modell', 'Art', 'Richtig', ...extra.map(([name]) => name), 'Abstand zum Maßstab', 'Dauer je Fall', 'Kosten'], rows.map((row) =>
    `<tr><td>${escapeHtml(row.model)}<br><span class="panel-copy">${day(row.recorded_at)}</span></td><td>${escapeHtml(row.kind_label)}</td><td>${percent(row.correct)}</td>${
      extra.map(([, cell]) => `<td>${cell(row)}</td>`).join('')}<td>${gapText(row)}</td><td>${seconds(row.milliseconds / row.cases)}</td><td>${row.cost_usd === null ? 'Eigener Betrieb' : dollars(row.cost_usd)}</td></tr>`));
}

export function benchmarkSection({ prediction, ...tasks }, names) {
  const later = ({ knowledge, after }) => (!knowledge ? 'Trainingsstand unbekannt' : after?.cases ? `${percent(after.correct)} bei ${Number(after.cases)} Fällen` : 'Keine Fälle');
  return `<section class="detail-panel"><h2>Vergleich mit externen Modellen</h2><p class="panel-copy">Modelle von Anthropic, OpenAI, Google und Mistral lösen dieselben Aufgaben. Maßstab ist das beste davon. Der Vergleich ergänzt die Schwellen und ersetzt sie nicht.</p>
    ${Object.entries(tasks).map(([id, rows]) => `<h3>${escapeHtml(names[id] ?? id)}</h3>${benchmarkTable(`Vergleich: ${escapeHtml(names[id] ?? id)}`, rows, [['Heikle Fälle', (row) => percent(row.careful)],
    ['Erfunden', (row) => Number(row.invented)], ['Bestanden', (row) => (row.passed ? 'Ja' : 'Nein')]])}`).join('')}
    <h3>Urteilsvorhersage</h3><p class="panel-copy">Urteile vor dem Trainingsstand kann ein Modell auswendig kennen. Aussagekräftig ist die Spalte für spätere Urteile.</p>${
      benchmarkTable('Vergleich an der Urteilsvorhersage', prediction, [['Unsicherheitsbereich', (row) => `${percent(row.low)} bis ${percent(row.high)}`], ['Nach dem Trainingsstand', later]])}
    <p class="panel-copy">Der Befehl <code>python3 -m backend.jobs.ai_benchmark</code> zeigt Umfang und geschätzte Kosten. Gesendet wird erst mit einer Kostengrenze.</p></section>`;
}
