/** KI-Agent: Zustand des Modells, Aufträge, Protokoll der Antworten, Messungen und Urteilsvorhersagen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const API = '/api/internal/legal';
const PAGE = '#/legal/ki-agent';
const day = (value) => escapeHtml(dayOf(value));
const percent = (value) => `${Math.round(Number(value) * 100)} %`;
const seconds = (value) => `${(Number(value) / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} s`;

/** Wer etwas vorgeschlagen hat. Ein Agent nennt Modell und Regelversion. */
export const authorText = (item) => escapeHtml(item.actor) + (item.author_kind === 'agent' ? ` (KI, ${escapeHtml(item.model)}, Regeln ${escapeHtml(item.ruleset)})` : '');

export function agentOverview(agent) {
  return `<section class="detail-panel"><h2>KI-Agent</h2><p>${agent.ready ? `Bereit mit ${escapeHtml(agent.model)}` : escapeHtml(agent.hint)}</p><p><a href="${PAGE}">Aufträge und Messungen ansehen</a></p></section>`;
}

function runText(run) {
  const count = (code) => run.answers.filter((item) => item.outcome === code).length;
  const parts = [[count('stored'), 'als Entwurf gespeichert'], [count('not_applicable'), 'nicht anwendbar'], [count('known'), 'schon vorhanden'], [count('rejected'), 'Antworten abgelehnt']].filter(([number]) => number);
  const spent = run.answers.reduce((sum, item) => sum + item.milliseconds, 0);
  return `<p>${escapeHtml(run.model)}, Regeln ${escapeHtml(run.ruleset)}, gestartet am ${day(run.started_at)}: ${parts.map(([number, text]) => `${number} ${text}`).join(' · ') || 'keine Antwort gespeichert'}${
    spent ? ` · ${seconds(spent)}` : ''}</p>${run.detail ? `<p class="panel-copy">${escapeHtml(run.detail)}</p>` : ''}${run.answers.length ? `<details><summary>Protokoll (${run.answers.length})</summary><ul class="legal-cited">${
    run.answers.map((item) => `<li><strong>${escapeHtml(item.outcome_label)}</strong>${item.attempt > 1 ? ' nach Rückfrage' : ''}${item.target_text ? `: ${escapeHtml(item.target_text)}` : ''}${
      item.detail ? `<p>${escapeHtml(item.detail)}</p>` : ''}${item.outcome === 'not_applicable' && item.reasoning ? `<p class="panel-copy">${escapeHtml(item.reasoning)}</p>` : ''}</li>`).join('')}</ul></details>` : ''}`;
}

export function orderCard(order, named = false) {
  const href = order.task === 'review' ? `#/legal/pruefungen/${Number(order.review_id)}` : `#/legal/${encodeURIComponent(order.act_id)}/${encodeURIComponent(order.key)}`;
  return `<article class="legal-decision">${named ? `<h3><a href="${href}">${escapeHtml(order.title)}</a></h3>` : ''}<p><span class="badge legal-agent-${escapeHtml(order.state.id)}">${escapeHtml(order.state.label)}</span>
    <span class="panel-copy">Auftrag von ${escapeHtml(order.actor)} am ${day(order.recorded_at)}</span></p>${order.runs.map(runText).join('')}</article>`;
}

/** Bereich an einem Prüfauftrag oder einer Vorschrift. */
export function agentPanel({ ready, model, hint, orders }, task) {
  const waiting = orders.some((order) => order.state.id === 'waiting');
  return `<h2>KI-Agent</h2><p>${escapeHtml(task)}. Die Vorschläge sind Entwürfe, freigeben können nur Menschen.</p>${
    ready ? `<p class="panel-copy">Modell: ${escapeHtml(model)}. Es erhält keine Kundendaten.</p><button class="secondary-button" type="button" data-order${waiting ? ' disabled' : ''}>KI-Agent beauftragen</button>${
      waiting ? ' <button class="secondary-button" type="button" data-refresh>Stand aktualisieren</button>' : ''}` : `<p class="panel-copy">${escapeHtml(hint)} <a href="${PAGE}">Mehr dazu</a></p>`}${
    orders.map((order) => orderCard(order)).join('')}<p role="status"></p>`;
}

/** Reagiert auf die Knöpfe des Bereichs. ``reload`` lädt die Seite mit dem neuen Stand. */
export function orderAgent(section, path, reload) {
  section.addEventListener('click', async ({ target }) => {
    if (!target.matches('[data-order], [data-refresh]')) return;
    target.disabled = true;
    try {
      if (target.matches('[data-order]')) await request(path, {});
      await reload();
    } catch (error) {
      target.disabled = false;
      section.querySelector('[role="status"]').textContent = error.message;
    }
  });
}

const dollars = (value) => `${Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
const reference = (kind) => (kind === 'reference' ? ' <span class="panel-copy">Frontier-Modell, nur Maßstab</span>' : '');

function checkCard({ model, kind, ruleset, cases, passed, figures, recorded_at: recorded }) {
  const wrong = (figures.wrong || []).map((item) => `<li>${escapeHtml(item.id)}: erwartet ${escapeHtml(item.expected || 'keine Aussage')}, erhalten ${escapeHtml(item.result === null ? 'nichts Verwertbares' : item.result || 'keine Aussage')}</li>`).join('');
  return `<article class="legal-decision"><p><span class="badge legal-agent-${passed ? 'done' : 'failed'}">${passed ? 'Bestanden' : 'Nicht bestanden'}</span> ${escapeHtml(model)}${reference(kind)}</p>
    <p>${percent(figures.correct)} richtig · ${percent(figures.usable)} verwertbar, davon beim ersten Versuch ${percent(figures.first)} aller Fälle · ${percent(figures.careful)} der heiklen Fälle richtig · ${
      seconds(figures.milliseconds / figures.cases)} je Fall</p><p class="panel-copy">${Number(figures.cases)} Fälle, ${escapeHtml(cases)}, Regeln ${escapeHtml(ruleset)}, ${day(recorded)}</p>${
      wrong ? `<details><summary>Abweichungen (${figures.wrong.length})</summary><ul class="legal-cited">${wrong}</ul></details>` : ''}</article>`;
}

const RUN_STATES = { open: ['waiting', 'Unvollständig'], better: ['done', 'Besser als die Vergleichswerte'], not_better: ['partial', 'Kein belegter Vorsprung'] };
const OUTCOMES = { dismissed: 'Klage abgewiesen', partly: 'Teilweise stattgegeben', granted: 'Stattgegeben' };
const RESULTS = { ...OUTCOMES, undecidable: 'Nicht entscheidbar', unusable: 'Nichts Verwertbares' };
const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${label}"><table><thead><tr>${
  head.map((title) => `<th>${title}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const runName = (run) => `${escapeHtml(run.model)}${run.with_law ? '' : ', ohne Vorschriften'}`;
const runBadge = (run) => `<span class="badge legal-agent-${RUN_STATES[run.state][0]}">${RUN_STATES[run.state][1]}</span>`;

/** Trefferquoten neben den Vergleichswerten, je Gruppe von Urteilen eine Zeile. */
function rates(figures, knowledge) {
  const groups = [['Alle Fälle', figures], ...(knowledge ? [[`Urteile nach dem Trainingsstand ${day(knowledge)}`, figures.after], ['Frühere Urteile', figures.before]] : [])];
  return table('Trefferquote und Vergleichswerte', ['Gruppe', 'Fälle', 'Modell richtig', 'Unsicherheitsbereich', 'Häufigster Ausgang', 'Wortzähler'], groups.map(([name, group]) =>
    `<tr><td>${name}</td><td>${Number(group.cases)}</td>${group.cases ? `<td>${percent(group.correct)}</td><td>${percent(group.low)} bis ${percent(group.high)}</td><td>${percent(group.baseline)}</td><td>${percent(group.simple)}</td>`
      : '<td colspan="4">Keine Fälle</td>'}</tr>`));
}

function predictionCard(run) {
  return `<article class="legal-decision"><h3><a href="${PAGE}/vorhersage/${Number(run.id)}">${runName(run)}</a></h3><p>${runBadge(run)}${reference(run.kind)} <span class="panel-copy">Sammlung ${Number(run.set_id)}, begonnen am ${day(run.started_at)}</span></p>${
    run.figures ? rates(run.figures, run.knowledge) : `<p>${Number(run.answered)} von ${Number(run.size)} Fällen beantwortet. Derselbe Befehl setzt den Lauf fort.</p>`}</article>`;
}

function setCard(item) {
  return `<article class="legal-decision"><p>Sammlung ${Number(item.id)}: ${Number(item.cases)} von ${Number(item.suitable)} geeigneten Urteilen, ${day(item.oldest)} bis ${day(item.newest)}</p>
    <p class="panel-copy">Regeln ${escapeHtml(item.ruleset)}, angelegt am ${day(item.recorded_at)}</p>${item.skipped.length ? `<details><summary>Ausgeschlossene Entscheidungen</summary><ul class="legal-cited">${
    item.skipped.map((entry) => `<li>${Number(entry.count).toLocaleString('de-DE')}: ${escapeHtml(entry.label)}</li>`).join('')}</ul></details>` : ''}</article>`;
}

function predictionSection(sets, runs) {
  return `<section class="detail-panel"><h2>Urteilsvorhersage</h2><p class="panel-copy">Das Modell erhält Sachverhalt und Vorschriften echter Urteile und sagt den Ausgang voraus. Tenor und Gründe sieht es nicht. Ein gutes Ergebnis belegt keine richtige Begründung und gibt kein Modell frei.</p>${
    runs.map(predictionCard).join('') || '<p>Noch keine Vorhersage. Sie startet auf dem Server mit <code>python3 -m backend.jobs.legal_prediction</code>.</p>'}
    <h3>Fallsammlungen</h3>${sets.map(setCard).join('') || '<p>Noch keine Sammlung. Sie entsteht mit <code>python3 -m backend.jobs.legal_prediction --cases 90</code>.</p>'}</section>`;
}

export function predictionPage(run) {
  const { figures } = run, names = (values) => escapeHtml(values.join(', ')) || 'keine';
  const facts = figures && [['Regeln', escapeHtml(run.ruleset)], ['Trainingsstand', run.knowledge ? day(run.knowledge) : 'Nicht angegeben. Das Modell kann Urteile auswendig kennen.'],
    ['Nicht entscheidbar', percent(figures.undecidable)], ['Verwertbar', percent(figures.usable)],
    ...(figures.provisions === null ? [] : [['Gewählte Vorschriften', `${percent(figures.provisions)} nennt auch das Gericht, bei blindem Griff wären es ${percent(figures.provisions_chance)}`]]),
    ...(figures.missing ? [['Entfallen', `${Number(figures.missing)} Fälle, weil die Quelle das Urteil zurückgezogen hat`]] : []), ['Dauer je Fall', seconds(figures.milliseconds / figures.cases)]];
  return `<a class="back-link" href="${PAGE}">← KI-Agent</a><div class="page-heading"><h1>Urteilsvorhersage</h1><p>${runName(run)}</p></div>
    <section class="detail-panel"><h2>Ergebnis</h2><p>${runBadge(run)}</p>${figures ? `${rates(figures, run.knowledge)}<dl class="legal-facts">${facts.map(([name, value]) => `<dt>${name}</dt><dd>${value}</dd>`).join('')}</dl>
      <h3>Vorhersage je Ausgang</h3>${table('Vorhersage je Ausgang', ['Ausgang des Urteils', ...Object.values(RESULTS)], Object.entries(OUTCOMES).map(([code, name]) =>
        `<tr><td>${name}</td>${Object.keys(RESULTS).map((result) => `<td>${result === code ? `<strong>${Number(figures.matrix[code][result])}</strong>` : Number(figures.matrix[code][result])}</td>`).join('')}</tr>`))}`
      : `<p>${Number(run.answered)} von ${Number(run.size)} Fällen beantwortet.</p>`}</section>
    <section class="detail-panel"><h2>Fälle</h2><p class="panel-copy">Die Begründungen stammen vom Modell und sind nicht geprüft.</p>${run.cases.map((item) => `<article class="legal-decision">
      <h3><a href="#/legal/entscheidungen/${encodeURIComponent(item.decision)}">${escapeHtml(item.name)}</a></h3><p><span class="badge legal-agent-${item.correct ? 'done' : 'failed'}">${item.correct ? 'Richtig' : 'Falsch'}</span> ${day(item.decided_on)}</p>
      <p>Urteil: ${escapeHtml(item.expected)} · Vorhersage: ${escapeHtml(item.result || 'nichts Verwertbares')}</p>${item.detail ? `<p>${escapeHtml(item.detail)}</p>` : ''}<details><summary>Begründung und Vorschriften</summary>
      <p>${escapeHtml(item.reasoning || 'Keine Begründung gespeichert.')}</p>${run.with_law ? `<p class="panel-copy">Vom Modell gewählt: ${names(item.chosen)}<br>Vorgelegt und vom Gericht genannt: ${names(item.cited)}</p>` : ''}</details></article>`).join('')
      || '<p>Noch keine Antwort.</p>'}</section>`;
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

export function benchmarkSection({ agent, prediction }) {
  const later = ({ knowledge, after }) => (!knowledge ? 'Trainingsstand unbekannt' : after?.cases ? `${percent(after.correct)} bei ${Number(after.cases)} Fällen` : 'Keine Fälle');
  return `<section class="detail-panel"><h2>Vergleich mit Frontier-Modellen</h2><p class="panel-copy">Die stärksten Modelle von Anthropic und OpenAI lösen dieselben Aufgaben. Maßstab ist das beste davon. Der KI-Agent nutzt sie nicht.</p>
    <h3>Prüffälle des KI-Agenten</h3>${benchmarkTable('Vergleich an den Prüffällen', agent, [['Heikle Fälle', (row) => percent(row.careful)], ['Bestanden', (row) => (row.passed ? 'Ja' : 'Nein')]])}
    <h3>Urteilsvorhersage</h3><p class="panel-copy">Urteile vor dem Trainingsstand kann ein Modell auswendig kennen. Aussagekräftig ist die Spalte für spätere Urteile.</p>${
      benchmarkTable('Vergleich an der Urteilsvorhersage', prediction, [['Unsicherheitsbereich', (row) => `${percent(row.low)} bis ${percent(row.high)}`], ['Nach dem Trainingsstand', later]])}
    <p class="panel-copy">Der Befehl <code>python3 -m backend.jobs.ai_benchmark</code> zeigt Umfang und geschätzte Kosten. Gesendet wird erst mit einer Kostengrenze.</p></section>`;
}

export function agentPage({ ready, model, hint, orders, checks, benchmarks, prediction_sets: sets, predictions }) {
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>KI-Agent</h1><p>Schlägt Interpretationen und Befunde als Entwurf vor. Freigeben können nur Menschen.</p></div>
    <section class="detail-panel"><h2>Modell</h2><p>${ready ? `Bereit mit ${escapeHtml(model)}.` : `${escapeHtml(hint)}${model ? ` (${escapeHtml(model)})` : ''}`}</p>${
      ready ? '' : '<p class="panel-copy">Die Einrichtung beschreibt <code>docs/ki-agent.md</code>. Die Messung startet auf dem Server mit <code>python3 -m backend.jobs.legal_agent --measure</code>.</p>'}</section>
    <section class="detail-panel"><h2>Aufträge</h2>${orders.map((order) => orderCard(order, true)).join('') || '<p>Noch kein Auftrag. Aufträge entstehen am Prüfauftrag oder an einer Vorschrift.</p>'}</section>
    <section class="detail-panel"><h2>Messungen</h2><p class="panel-copy">Die Prüffälle sind erfunden. Sie messen Texttreue und den Umgang mit Lücken, kein juristisches Fachwissen.</p>${
      checks.map(checkCard).join('') || '<p>Noch keine Messung.</p>'}</section>${benchmarkSection(benchmarks)}${predictionSection(sets, predictions)}`;
}

export async function mountAgent(root, run, setTitle) {
  const data = await request(run ? `${API}/predictions/${run}` : `${API}/agent`);
  if (!root.isConnected) return;
  root.innerHTML = run ? predictionPage(data) : agentPage(data);
  setTitle(run ? 'Urteilsvorhersage' : 'KI-Agent');
}
