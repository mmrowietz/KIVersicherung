/** Projektstand: Was wartet auf eine Person, was geht als Nächstes, was ist blockiert und was fertig? Nur lesend. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayText } from '../shared/dates.mjs';

const API = '/api/technical/project-status';
const docs = (names) => names.map((name) => `<code>docs/${escapeHtml(name)}</code>`).join(' ');
const blocker = (item) => `<li>${item.ref ? `<strong>${escapeHtml(item.ref)}:</strong> ` : ''}${escapeHtml(item.text)}</li>`;
const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${escapeHtml(label)}"><table><thead><tr>${
  head.map((name) => `<th>${escapeHtml(name)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

export function stepList(steps) {
  if (!steps.length) return '<p>Keine Schritte.</p>';
  return `<ul class="status-steps">${steps.map((step) => `<li><h3><span class="status-number">${Number(step.id)}</span> ${escapeHtml(step.title)}</h3>
    <p class="panel-copy">${[step.area, step.size && `Umfang ${step.size}`, step.state.id === 'partly' && step.state.label, step.model].filter(Boolean).map(escapeHtml).join(' · ')}</p>
    ${step.rest ? `<p>${escapeHtml(step.rest)}</p>` : ''}${step.blockers.length ? `<p>Wartet auf:</p><ul class="responsibilities">${step.blockers.map(blocker).join('')}</ul>` : ''}
    <p class="panel-copy">${docs(step.docs)}</p></li>`).join('')}</ul>`;
}

const decisionTable = (items) => table('Offene Entscheidungen', ['Nr.', 'Frage', 'Vorschlag', 'Hält auf'], items.map((item) => [escapeHtml(item.id), escapeHtml(item.question),
  escapeHtml(item.answer || 'Kein Vorschlag'), item.holds.length ? `Schritt ${item.holds.map(Number).join(', ')}` : '–']));

export function statusPage(data) {
  const group = (id) => data.groups.find((item) => item.id === id);
  const panel = (id, copy) => `<section class="detail-panel" id="status-${id}"><h2>${escapeHtml(group(id).label)} (${group(id).steps.length})</h2><p class="panel-copy">${copy}</p>${stepList(group(id).steps)}</section>`;
  const folded = (title, count, body) => `<details class="detail-panel"><summary><strong>${escapeHtml(title)} (${count})</strong></summary>${body}</details>`;
  return `<div class="page-heading"><h1>Projektstand</h1><p>${Number(data.done)} von ${Number(data.total)} Schritten sind fertig. ${group('next').steps.length} lassen sich sofort beginnen,
      ${data.open_decisions.length} Entscheidungen sind offen.</p>
      <progress class="status-progress" max="${Number(data.total)}" value="${Number(data.done)}" aria-label="Fertige Schritte"></progress></div>
    <section class="detail-panel" id="status-you"><h2>Wartet auf dich</h2>${data.todos.map((item) => `<h3 class="step-subtitle"><a href="${escapeHtml(item.href)}">${escapeHtml(item.title)}</a></h3>
      <p>${escapeHtml(item.why)}</p><p class="panel-copy">${escapeHtml(item.where)}, Rolle ${escapeHtml(item.role)}</p>`).join('')}
      <h3 class="step-subtitle">Offene Entscheidungen</h3>${data.open_decisions.length ? decisionTable(data.open_decisions) : '<p>Keine.</p>'}</section>
    ${panel('next', 'Freigegeben, und nichts steht im Weg.')}${panel('blocked', 'Freigegeben, aber etwas anderes muss zuerst fertig sein.')}${panel('proposed', 'Ausgearbeitet, aber noch nicht zur Umsetzung freigegeben.')}
    ${folded(group('postponed').label, group('postponed').steps.length, stepList(group('postponed').steps))}
    ${folded(group('done').label, group('done').steps.length, table('Fertige Schritte', ['Schritt', 'Inhalt', 'Bereich', 'Anmerkung', 'Beschreibung'], group('done').steps.map((step) =>
      [Number(step.id), escapeHtml(step.title), escapeHtml(step.area), escapeHtml(step.rest || '–'), docs(step.docs)])))}
    ${folded('Alle Entscheidungen', data.decisions.length, table('Alle Entscheidungen', ['Nr.', 'Frage', 'Stand', 'Antwort', 'Einzelheiten'], data.decisions.map((item) =>
      [escapeHtml(item.id), escapeHtml(item.question), escapeHtml(item.state.label) + (item.date ? ` am ${escapeHtml(dayText(item.date))}` : ''), escapeHtml(item.answer || '–'), docs(item.docs)])))}
    ${folded('Ideen und Vorgaben', data.entries.length, table('Ideen und Vorgaben', ['Nr.', 'Bereich', 'Inhalt', 'Stand', 'Schritte', 'Anmerkung'], data.entries.map((item) =>
      [escapeHtml(item.id), escapeHtml(item.area), escapeHtml(item.title), escapeHtml(item.state.label), item.steps.map(Number).join(', ') || '–', escapeHtml(item.note || '–')])))}`;
}

export async function mountProjectStatus(root) {
  root.innerHTML = '<div class="notice">Projektstand wird geladen …</div>';
  try {
    const data = await request(API);
    if (root.isConnected) root.innerHTML = statusPage(data);
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
