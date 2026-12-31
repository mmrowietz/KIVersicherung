/** Messungen von Sprachmodellen: Prüffälle, Vergleich mit Frontier-Modellen und Kosten. */
import { escapeHtml } from './claims.mjs';
import { dayOf } from './dates.mjs';

const day = (value) => escapeHtml(dayOf(value));
const percent = (value) => `${Math.round(Number(value) * 100)} %`;
const seconds = (value) => `${(Number(value) / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} s`;
export const table = (label, head, rows) => `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="${label}"><table><thead><tr>${
  head.map((title) => `<th>${title}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
export const dollars = (value) => `${Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
export const reference = (kind) => (kind === 'reference' ? ' <span class="panel-copy">Frontier-Modell, nur Maßstab</span>' : '');

export function checkCard({ model, kind, ruleset, cases, passed, figures, recorded_at: recorded }) {
  const wrong = (figures.wrong || []).map((item) => `<li>${escapeHtml(item.id)}: erwartet ${escapeHtml(item.expected || 'keine Aussage')}, erhalten ${escapeHtml(item.result === null ? 'nichts Verwertbares' : item.result || 'keine Aussage')}</li>`).join('');
  return `<article class="legal-decision"><p><span class="badge legal-agent-${passed ? 'done' : 'failed'}">${passed ? 'Bestanden' : 'Nicht bestanden'}</span> ${escapeHtml(model)}${reference(kind)}</p>
    <p>${percent(figures.correct)} richtig · ${percent(figures.usable)} verwertbar, davon beim ersten Versuch ${percent(figures.first)} aller Fälle · ${percent(figures.careful)} der heiklen Fälle richtig · ${
      seconds(figures.milliseconds / figures.cases)} je Fall</p><p class="panel-copy">${Number(figures.cases)} Fälle, ${escapeHtml(cases)}, Regeln ${escapeHtml(ruleset)}, ${day(recorded)}</p>${
      wrong ? `<details><summary>Abweichungen (${figures.wrong.length})</summary><ul class="legal-cited">${wrong}</ul></details>` : ''}</article>`;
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
  return `<section class="detail-panel"><h2>Vergleich mit Frontier-Modellen</h2><p class="panel-copy">Modelle von Anthropic, OpenAI, Google und Mistral lösen dieselben Aufgaben. Maßstab ist das beste davon. Der KI-Agent nutzt sie nicht.</p>
    <h3>Prüffälle des KI-Agenten</h3>${benchmarkTable('Vergleich an den Prüffällen', agent, [['Heikle Fälle', (row) => percent(row.careful)], ['Bestanden', (row) => (row.passed ? 'Ja' : 'Nein')]])}
    <h3>Urteilsvorhersage</h3><p class="panel-copy">Urteile vor dem Trainingsstand kann ein Modell auswendig kennen. Aussagekräftig ist die Spalte für spätere Urteile.</p>${
      benchmarkTable('Vergleich an der Urteilsvorhersage', prediction, [['Unsicherheitsbereich', (row) => `${percent(row.low)} bis ${percent(row.high)}`], ['Nach dem Trainingsstand', later]])}
    <p class="panel-copy">Der Befehl <code>python3 -m backend.jobs.ai_benchmark</code> zeigt Umfang und geschätzte Kosten. Gesendet wird erst mit einer Kostengrenze.</p></section>`;
}

export const checkSection = (checks) => `<section class="detail-panel"><h2>Messungen</h2><p class="panel-copy">Die Prüffälle sind erfunden. Sie messen Texttreue und den Umgang mit Lücken, kein juristisches Fachwissen.</p>${
  checks.map(checkCard).join('') || '<p>Noch keine Messung. Sie startet auf dem Server mit <code>python3 -m backend.jobs.legal_agent --measure</code>.</p>'}</section>`;
