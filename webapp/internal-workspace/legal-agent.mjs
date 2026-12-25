/** KI-Agent: Zustand des Modells, Aufträge, Protokoll der Antworten und Messungen. */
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

function checkCard({ model, ruleset, cases, passed, figures, recorded_at: recorded }) {
  const wrong = (figures.wrong || []).map((item) => `<li>${escapeHtml(item.id)}: erwartet ${escapeHtml(item.expected || 'keine Aussage')}, erhalten ${escapeHtml(item.result === null ? 'nichts Verwertbares' : item.result || 'keine Aussage')}</li>`).join('');
  return `<article class="legal-decision"><p><span class="badge legal-agent-${passed ? 'done' : 'failed'}">${passed ? 'Bestanden' : 'Nicht bestanden'}</span> ${escapeHtml(model)}</p>
    <p>${percent(figures.correct)} richtig · ${percent(figures.usable)} verwertbar, davon beim ersten Versuch ${percent(figures.first)} aller Fälle · ${percent(figures.careful)} der heiklen Fälle richtig · ${
      seconds(figures.milliseconds / figures.cases)} je Fall</p><p class="panel-copy">${Number(figures.cases)} Fälle, ${escapeHtml(cases)}, Regeln ${escapeHtml(ruleset)}, ${day(recorded)}</p>${
      wrong ? `<details><summary>Abweichungen (${figures.wrong.length})</summary><ul class="legal-cited">${wrong}</ul></details>` : ''}</article>`;
}

export function agentPage({ ready, model, hint, orders, checks }) {
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>KI-Agent</h1><p>Schlägt Interpretationen und Befunde als Entwurf vor. Freigeben können nur Menschen.</p></div>
    <section class="detail-panel"><h2>Modell</h2><p>${ready ? `Bereit mit ${escapeHtml(model)}.` : `${escapeHtml(hint)}${model ? ` (${escapeHtml(model)})` : ''}`}</p>${
      ready ? '' : '<p class="panel-copy">Die Einrichtung beschreibt <code>docs/ki-agent.md</code>. Die Messung startet auf dem Server mit <code>python3 -m backend.jobs.legal_agent --measure</code>.</p>'}</section>
    <section class="detail-panel"><h2>Aufträge</h2>${orders.map((order) => orderCard(order, true)).join('') || '<p>Noch kein Auftrag. Aufträge entstehen am Prüfauftrag oder an einer Vorschrift.</p>'}</section>
    <section class="detail-panel"><h2>Messungen</h2><p class="panel-copy">Die Prüffälle sind erfunden. Sie messen Texttreue und den Umgang mit Lücken, kein juristisches Fachwissen.</p>${
      checks.map(checkCard).join('') || '<p>Noch keine Messung.</p>'}</section>`;
}

export async function mountAgent(root, setTitle) {
  const data = await request(`${API}/agent`);
  if (!root.isConnected) return;
  root.innerHTML = agentPage(data);
  setTitle('KI-Agent');
}
