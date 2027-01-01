/** Automatische Abläufe: Verzeichnis, Schalter, Regelfreigabe, Stichproben und Berichte für die Geschäftsleitung. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/oversight';
const number = (value) => value === null || value === undefined ? '–' : Number(value).toLocaleString('de-DE');
const percent = (value) => value === null || value === undefined ? '–' : `${number(value)} %`;
const form = (action, code, fields, button, primary = false) => `<form class="application-form" data-oversight="${action}" data-target="${escapeHtml(code)}">${fields}
  <button class="${primary ? 'primary-button' : 'filter'}">${button}</button></form>`;
const text = (label, name, required = true) => `<label>${label} <textarea name="${name}" rows="2" maxlength="500"${required ? ' required' : ''}></textarea></label>`;
const person = ({ name, active }) => `${name}${active ? '' : ' (Konto nicht mehr aktiv)'}`;

function facts(process) {
  const { owner, release, switch: last } = process;
  return [`Regelversion ${process.ruleset}`, `Grundlage: ${process.provisions}`,
    owner ? `Verantwortlich: ${person(owner.owner)}, Vertretung: ${person(owner.deputy)}` : 'Noch keine verantwortliche Person benannt',
    release && (release.origin === 'initial' ? `Regel ${release.ruleset} beim Einrichten übernommen` : `Regel ${release.ruleset} freigegeben am ${dayOf(release.recorded_at)} von ${release.recorded_by}`),
    last && `${last.state === 'paused' ? 'Angehalten' : 'Fortgesetzt'} am ${dayOf(last.recorded_at)} von ${last.recorded_by}: ${last.reason}`].filter(Boolean);
}

const evidenceText = (evidence) => evidence ? `<h4>Nachweis zur Regel</h4><ul>${evidence.lines.map((line) => `<li>${escapeHtml(line)}</li>`).join('')}</ul>${evidence.blocked ? `<div class="notice">${escapeHtml(evidence.blocked)}</div>` : ''}` : '';

export function controls(process, staff, canAssign) {
  const names = (selected) => `<option value="">Bitte wählen</option>${staff.map((name) => `<option${name === selected ? ' selected' : ''}>${escapeHtml(name)}</option>`).join('')}`;
  const assign = canAssign ? `<details><summary>Zuständige festlegen</summary>${form('owner', process.code, `<label>Verantwortliche Person <select name="owner" required>${names(process.owner?.owner.name)}</select></label>
    <label>Vertretung <select name="deputy" required>${names(process.owner?.deputy.name)}</select></label>`, 'Speichern')}</details>` : '';
  if (!process.can_control) return assign;
  if (process.state === 'running') return `${assign}<details><summary>Anhalten</summary><p>${escapeHtml(process.held)}</p>${form('pause', process.code, text('Begründung', 'reason'), 'Ablauf anhalten')}</details>`;
  if (process.state === 'paused') return `${assign}${form('resume', process.code, text('Begründung', 'reason'), 'Ablauf fortsetzen', true)}`;
  if (process.evidence?.blocked) return assign;
  return `${assign}${form('release', process.code, `<input type="hidden" name="ruleset" value="${escapeHtml(process.ruleset)}">${text('Was wurde getestet, und was kam heraus?', 'test')}${
    process.decides ? text('Welche Folgen hat die Regel für Kunden?', 'impact') : ''}`, `Regel ${escapeHtml(process.ruleset)} freigeben`, true)}`;
}

export function processCard(process, staff, canAssign) {
  const held = process.state === 'running' ? '' : `<p>${escapeHtml(process.held)}</p>${process.waiting === null ? '' : `<p><strong>Wartende Fälle: ${number(process.waiting)}</strong></p>`}
    <p><a href="${escapeHtml(process.page)}">Fälle im Arbeitsbereich öffnen</a></p>`;
  const ai = process.ai ? `<p>${process.ai.model ? `Modell: ${escapeHtml(process.ai.model)}. ` : ''}${escapeHtml(process.ai.hint)} Anfragen ohne Antwort in den letzten 30 Tagen: ${number(process.ai.failures)}</p>` : '';
  return `<article class="application-card" id="${escapeHtml(process.code)}"><h3>${escapeHtml(process.title)} <span class="badge">${escapeHtml(process.state_label)}</span></h3>
    <p>${escapeHtml(process.purpose)}</p>${ai}${held}<ul>${facts(process).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>
    <p>Gutachten: ${process.opinions.map((code) => `<a href="#/legal/gutachten/${escapeHtml(code)}">${escapeHtml(code)}</a>`).join(', ')}</p>${evidenceText(process.evidence)}${controls(process, staff, canAssign)}</article>`;
}

/** ``figures`` je Kennung. Zahlen gelten je Ablauf, nie je Person. */
export function figureTable(titles, figures) {
  return `<div class="db-scroll"><table><thead><tr><th>Ablauf</th><th>Fälle</th><th>Ohne Menschen</th><th>Läufe</th><th>Dauer je Lauf</th><th>Fehler</th><th>Angehalten</th><th>Stichproben mit Abweichung</th></tr></thead><tbody>${
    Object.entries(figures).map(([code, item]) => `<tr><th scope="row">${escapeHtml(titles[code] ?? code)}</th><td>${number(item.cases)}</td><td>${percent(item.without_person)}</td><td>${number(item.runs)}</td>
      <td>${item.seconds === null ? '–' : `${number(item.seconds)} s`}</td><td>${number(item.failed)}</td><td>${number(item.pauses)}</td>
      <td>${number(item.samples.deviation)} von ${number(item.samples.deviation + item.samples.correct)}${item.samples.open ? `, ${number(item.samples.open)} offen` : ''}</td></tr>`).join('')}</tbody></table></div>`;
}

export const deviationList = (items) => `<ul>${items.map((item) => `<li>${escapeHtml(`${item.label}: ${item.decided ? `${number(item.deviating)} von ${number(item.decided)} (${percent(item.share)})` : 'noch keine Entscheidung'}`)}</li>`).join('')}</ul>`;

export function sampleCard(sample) {
  const about = [sample.decided_at && `Entschieden am ${dayOf(sample.decided_at)}`, sample.policy_id ? `Police ${sample.policy_id}` : sample.application_id && `Antrag ${sample.application_id}`,
    `gezogen am ${dayOf(sample.drawn_on)}`].filter(Boolean).join(' · ');
  const result = [sample.decision, sample.summary].filter(Boolean).join(': ') || 'Der Eintrag liegt nicht mehr vor.';
  const review = sample.outcome ? `<p>${escapeHtml(`${sample.outcome_label}, geprüft am ${dayOf(sample.reviewed_at)} von ${sample.reviewed_by}${sample.note ? `: ${sample.note}` : ''}`)}</p>`
    : form('review', sample.id, `<label>Ergebnis <select name="outcome" required><option value="">Bitte wählen</option><option value="correct">Richtig entschieden</option><option value="deviation">Abweichung</option></select></label>
      ${text('Anmerkung, bei einer Abweichung nötig', 'note', false)}`, 'Ergebnis speichern', true);
  return `<article class="application-card"><h3>${escapeHtml(sample.title)}</h3><p>${escapeHtml(result)}</p><p><small>${escapeHtml(about)}</small></p>${review}</article>`;
}

export function oversightView(data) {
  const titles = Object.fromEntries(data.processes.map((item) => [item.code, item.title])), stopped = data.processes.filter((item) => item.state !== 'running');
  const open = data.samples.filter((item) => !item.outcome), reviewed = data.samples.filter((item) => item.outcome);
  const cards = (items) => items.map((item) => processCard(item, data.staff, data.can_assign)).join('');
  const ownerless = data.processes.filter((item) => !item.owner).length;
  return `${stopped.length ? `<section class="detail-panel"><h2>Entscheiden gerade nichts (${stopped.length})</h2>${cards(stopped)}</section>` : ''}
    <section class="detail-panel"><h2>Laufende Abläufe (${data.processes.length - stopped.length})</h2>${ownerless ? `<p class="scope-note">${ownerless} Abläufe haben noch keine verantwortliche Person. Sie benennt die Geschäftsleitung.</p>` : ''}
      ${cards(data.processes.filter((item) => item.state === 'running'))}</section>
    <section class="detail-panel"><h2>Offene Stichproben (${open.length})</h2><p>${escapeHtml(`Regel ${data.sample_rules.version}: ${data.sample_rules.percent} % der automatischen Entscheidungen, mindestens eine je Ablauf und Monat.`)}</p>
      ${open.map(sampleCard).join('') || '<p>Keine Stichprobe offen.</p>'}${reviewed.length ? `<details><summary>Geprüfte Stichproben (${reviewed.length})</summary>${reviewed.map(sampleCard).join('')}</details>` : ''}</section>
    <section class="detail-panel"><h2>Kennzahlen der letzten ${number(data.days)} Tage</h2><p>Die Zahlen gelten je Ablauf, nie je Mitarbeitendem.</p>
      ${figureTable(titles, Object.fromEntries(data.processes.map((item) => [item.code, item.figures])))}<h3>Abweichungen vom Vorschlag</h3>${deviationList(data.deviations)}</section>
    <section class="detail-panel"><h2>Monatsberichte für die Geschäftsleitung</h2>${data.reports.map((report) => `<details><summary>${escapeHtml(report.period)}</summary>${figureTable(titles, report.processes)}
      ${deviationList(report.deviations)}<p>${escapeHtml(report.without_owner.length ? `Ohne verantwortliche Person: ${report.without_owner.map((code) => titles[code] ?? code).join(', ')}.` : 'Alle Abläufe hatten eine verantwortliche Person.')}</p></details>`).join('')
      || '<p>Der erste Bericht entsteht mit dem nächsten Tageslauf.</p>'}</section>`;
}

export function oversightRequest(action, target, values) {
  const value = (name) => values.get(name)?.trim() ?? '';
  if (action === 'review') return [`${BASE}/samples/${Number(target)}/review`, { outcome: value('outcome'), ...(value('note') && { note: value('note') }) }];
  const names = { owner: ['owner', 'deputy'], pause: ['reason'], resume: ['reason'], release: ['ruleset', 'test', ...(values.get('impact') === null || values.get('impact') === undefined ? [] : ['impact'])] }[action];
  return [`${BASE}/processes/${encodeURIComponent(target)}/${action}`, Object.fromEntries(names.map((name) => [name, value(name)]))];
}

const messages = { owner: 'Zuständige gespeichert.', pause: 'Ablauf angehalten. Er entscheidet ab sofort nichts mehr.', resume: 'Ablauf fortgesetzt. Wartende Fälle bearbeitet der nächste Lauf.',
  release: 'Regel freigegeben.', review: 'Ergebnis gespeichert.' };

export async function mountOversight(root) {
  root.innerHTML = `<div class="page-heading"><h1>Automatische Abläufe</h1><p>Was die App ohne Menschen entscheidet, wer dafür verantwortlich ist und wie gut es läuft.</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = oversightView(await request(BASE)); };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { oversight, target } = event.target.dataset, button = event.target.querySelector('button');
    button.disabled = true;
    try {
      await request(...oversightRequest(oversight, target, new FormData(event.target)));
      await load();
      status.textContent = messages[oversight];
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
