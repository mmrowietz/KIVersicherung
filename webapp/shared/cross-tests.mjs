/** „Modelle prüfen Modelle“: Läufe starten und Ergebnisse zeigen, erzeugte Testfälle beurteilen. */
import { escapeHtml } from './claims.mjs';
import { dayOf } from './dates.mjs';
import { dollars, table } from './model-measurements.mjs';

const percent = (value) => (value === null ? '–' : `${Math.round(Number(value) * 100)} %`);
const STATES = { running: 'Läuft', complete: 'Abgeschlossen', interrupted: 'Unterbrochen' };
const SELECTED = { deviation: 'Abweichende Antwort', sample: 'Stichprobe bestandener Fälle' };

function runCard(run, areas) {
  const rows = run.models.map(({ model, figures }) => `<tr><td>${escapeHtml(model)}</td><td>${Number(figures.cases)}</td><td>${percent(figures.correct)}</td><td>${percent(figures.usable)}</td><td>${
    percent(figures.careful)}</td><td>${figures.cases ? percent(1 - figures.confirmed / figures.cases) : '–'}</td><td>${figures.cost_usd === null ? 'Eigener Betrieb' : dollars(figures.cost_usd)}</td><td>${
    Math.round(figures.milliseconds / 1000).toLocaleString('de-DE')} s</td></tr>`);
  return `<article class="legal-decision"><p><span class="badge legal-agent-${run.state === 'complete' ? 'done' : run.state === 'interrupted' ? 'failed' : 'waiting'}">${escapeHtml(STATES[run.state])}</span> ${
    escapeHtml(areas[run.area])}, Lauf ${Number(run.id)} vom ${escapeHtml(dayOf(run.recorded_at))}</p>
    <p class="panel-copy">${Number(run.cases)} von ${Number(run.planned)} Fällen erzeugt · ${Number(run.to_review)} zur Prüfung, davon ${Number(run.open)} offen · Kostengrenze ${dollars(run.max_cost_usd)}</p>${
    run.detail ? `<p>${escapeHtml(run.detail)}</p>` : ''}${table('Ergebnisse je Modell', ['Modell', 'Fälle', 'Richtig', 'Verwertbar', 'Heikle richtig', 'Ungeprüft', 'Kosten', 'Dauer'], rows)}${
    run.state === 'interrupted' ? `<button type="button" class="filter" data-resume-run="${Number(run.id)}">Lauf fortsetzen</button>` : ''}</article>`;
}

export function crossTestSection({ areas, models, runs, cases, sample_share: share, sample_minimum: minimum }) {
  const boxes = models.map((item) => `<label class="check"><input type="checkbox" name="model" value="${escapeHtml(JSON.stringify([item.path, item.model]))}"${item.obstacle ? ' disabled' : ''}> <span>${
    escapeHtml(item.model)} <span class="panel-copy">Familie ${escapeHtml(item.family)}${item.obstacle ? `. ${escapeHtml(item.obstacle)}` : ''}</span></span></label>`).join('');
  return `<section class="detail-panel"><h2>Modelle prüfen Modelle</h2>
    <p class="panel-copy">Jedes Modell erzeugt erfundene Testfälle für die anderen. Ein Lauf hat ${Number(cases)} Fälle. Zur Prüfung kommen abweichende Antworten und ${percent(share)} der bestandenen Fälle, mindestens ${
      Number(minimum)}. Ungeprüfte Fälle zählen mit. Ein Lauf gibt kein Modell frei. Seine Fälle dienen erst der Messung, wenn die Rolle legal sie übernimmt.</p>
    <form class="application-form" data-cross-test><label>Aufgabe <select name="area">${Object.entries(areas).map(([id, name]) => `<option value="${escapeHtml(id)}">${escapeHtml(name)}</option>`).join('')}</select></label>
      <fieldset><legend>Modelle aus mindestens zwei Familien</legend>${boxes || '<p>Kein Modell eingerichtet.</p>'}</fieldset>
      <label>Kostengrenze in US-Dollar <input name="max_cost" type="number" min="0" max="1000" step="0.01" required></label>
      <button type="submit" class="primary-button">Lauf starten</button></form>
    ${runs.map((run) => runCard(run, areas)).join('') || '<p>Noch kein Lauf.</p>'}</section>`;
}

function caseContent(area, content) {
  const [name, title, text] = content.provision;
  const sources = (content.sources || []).map(([court, lead], number) => `<li><strong>Q${number + 1}</strong> ${escapeHtml(court)}: ${escapeHtml(lead)}</li>`).join('');
  return `<p><strong>${escapeHtml(name)} ${escapeHtml(title)}</strong></p><p class="legal-text">${escapeHtml(text)}</p>${
    area === 'review' ? `<p>Prüfpunkt: ${escapeHtml(content.point)}</p>` : `<ul class="legal-cited">${sources}</ul>`}`;
}

export function testCaseCard(item, answers, areas, faulty) {
  const label = (value) => (value === null ? 'Nichts Verwertbares' : answers[item.area][value] || value);
  const options = Object.entries(answers[item.area]).filter(([value]) => item.area === 'review' || !value || Number(value.slice(1)) <= item.content.sources.length)
    .map(([value, name]) => `<option value="${escapeHtml(value)}">${escapeHtml(name)}</option>`).join('');
  return `<article class="legal-decision" data-case="${Number(item.id)}"><p><span class="badge legal-agent-waiting">${escapeHtml(SELECTED[item.kind])}</span> ${escapeHtml(areas[item.area])}${
    item.judged ? ' <span class="panel-copy">Ein Urteil liegt vor</span>' : ''}</p>${caseContent(item.area, item.content)}
    <p>Vorgabe des erzeugenden Modells (${escapeHtml(item.model)}): <strong>${escapeHtml(label(item.expected))}</strong><br>${escapeHtml(item.content.reasoning)}</p>
    <ul class="legal-cited">${item.answers.map((answer) => `<li>${escapeHtml(answer.model)}: ${escapeHtml(label(answer.result))}</li>`).join('')}</ul>
    <form class="application-form" data-verdict><label>Richtige Antwort <select name="verdict" required><option value="">Bitte wählen</option>${options}<option value="${escapeHtml(faulty)}">Fall fehlerhaft oder nicht eindeutig</option></select></label>
      <label>Begründung <input name="reason" required maxlength="500"></label><button type="submit" class="primary-button">Urteil speichern</button></form></article>`;
}

/** Läufe, deren Fälle die Rolle legal in den Fallbestand übernehmen oder zurückziehen kann. */
export function adoptionSection({ runs, areas, adoptions, can_decide: allowed }) {
  const card = (run) => `<article class="legal-decision"><p><span class="badge legal-agent-${run.adopted ? 'done' : 'waiting'}">${run.adopted ? 'Übernommen' : 'Nicht übernommen'}</span> ${escapeHtml(areas[run.area])}, Lauf ${
    Number(run.id)} vom ${escapeHtml(dayOf(run.recorded_at))}</p><p>${Number(run.cases)} verwendbare Fälle, davon ${Number(run.unchecked)} ohne Prüfung durch eine Person.${run.open ? ` Noch ${Number(run.open)} zu beurteilen.` : ''}</p>${
    allowed && (run.adopted || !run.open) ? `<form class="application-form" data-adoption="${Number(run.id)}" data-adopt="${!run.adopted}"><label>Begründung <input name="reason" required maxlength="500"></label>
      <button type="submit" class="${run.adopted ? 'filter' : 'primary-button'}">${run.adopted ? 'Fälle zurückziehen' : 'Fälle übernehmen'}</button></form>` : ''}</article>`;
  const rows = adoptions.map((item) => `<tr>${[dayOf(item.recorded_at), item.actor, `Lauf ${Number(item.run_id)}`, item.outcome === 'adopted' ? 'Übernommen' : 'Zurückgezogen', item.reason].map((cell) => `<td>${escapeHtml(cell)}</td>`).join('')}</tr>`);
  return `<section class="detail-panel"><h2>Läufe übernehmen</h2><p class="panel-copy">Übernommene Fälle gehören zum Bestand, an dem Modelle gemessen werden. <strong>Jede Änderung beendet alle Messungen und Freigaben der Aufgabe.</strong> Der KI-Agent ruht dort, bis neu gemessen und freigegeben ist.</p>${
    runs.map(card).join('') || '<p>Noch kein abgeschlossener Lauf.</p>'}${rows.length ? `<details><summary>Verlauf</summary>${table('Verlauf der Übernahmen', ['Tag', 'Von', 'Lauf', 'Ergebnis', 'Begründung'], rows)}</details>` : ''}</section>`;
}

export function testCasePage({ cases, open, waiting_for_others: others = 0, answers, areas, faulty }) {
  return `<section class="detail-panel"><h2>Testfälle beurteilen</h2>
    <p class="panel-copy">Modelle haben diese Fälle erfunden. Zwei Personen müssen übereinstimmen, sonst entscheidet eine dritte. Sie sehen die Urteile anderer nicht.</p>
    <p>${Number(open)} offen${others ? `, davon ${Number(others)} bei anderen Personen` : ''}</p>${
    cases.map((item) => testCaseCard(item, answers, areas, faulty)).join('') || '<p>Kein Fall wartet auf Ihr Urteil.</p>'}</section>`;
}
