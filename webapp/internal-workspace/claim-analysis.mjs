/** Schadenauswertung mit KI: starten, Vorschläge mit Textstelle zeigen und einzeln prüfen. Lädt getrennt vom Schaden, der auch ohne Auswertung bearbeitet wird. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { momentOf } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';

const REFRESH = 5000;
const BADGES = { completed: 'done', partial: 'partial', rejected_output: 'failed', failed: 'failed' };
const list = (items) => `<ul>${items.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul>`;

function reviewText({ review }) {
  if (!review) return '';
  return `<p>${escapeHtml([`${review.label} von ${review.recorded_by} am ${momentOf(review.recorded_at)}`, review.value_label && `richtig ist „${review.value_label}“`,
    review.reason && `Begründung: ${review.reason}`].filter(Boolean).join(' · '))}</p>`;
}

function reviewForms(finding) {
  const id = `<input type="hidden" name="finding_id" value="${Number(finding.id)}">`;
  const accept = finding.review?.outcome === 'accepted' ? '' : `<form data-analysis-review>${id}<input type="hidden" name="outcome" value="accepted"><button class="filter">Übernehmen</button></form>`;
  return `${accept}<details><summary>Berichtigen oder verwerfen</summary><form class="application-form" data-analysis-review>${id}
    <label>Ergebnis <select name="choice" required><option value="">Bitte wählen</option>${finding.choices.map((choice) => `<option value="${escapeHtml(choice.code)}">Richtig ist: ${escapeHtml(choice.label)}</option>`).join('')}
      <option value="-">Vorschlag verwerfen</option></select></label>
    <label>Begründung <input name="reason" maxlength="2000" required></label><button class="primary-button">Prüfung speichern</button></form></details>`;
}

const heading = (finding) => `<h5>${escapeHtml(finding.label)}: ${escapeHtml(finding.value_label)}</h5>`;

function featureCard(finding, act) {
  return `<article class="legal-decision">${heading(finding)}<p>„<span class="claim-text">${escapeHtml(finding.quote)}</span>“ <span class="panel-copy">Quelle ${escapeHtml(finding.source)}, Sicherheit laut Modell: ${escapeHtml(finding.confidence)}</span></p>${
    reviewText(finding)}${act ? reviewForms(finding) : ''}</article>`;
}

function opinionCard(finding, act) {
  const terms = finding.terms.map((term) => `<li><strong>${escapeHtml(term.effect)}</strong>, ${term.kind === 'promise' ? 'Leistung' : 'Ausschluss'} „${escapeHtml(term.coverage)}“: „${escapeHtml(term.quote)}“<br>${escapeHtml(term.reasoning)}</li>`);
  return `<article class="legal-decision">${heading(finding)}<p class="claim-text">${escapeHtml(finding.explanation)}</p><p class="panel-copy">Sicherheit laut Modell: ${escapeHtml(finding.confidence)}</p>
    ${terms.length ? `<ul>${terms.join('')}</ul>` : '<p>Keine Bestimmung genannt.</p>'}${finding.open_questions.length ? `<p>Offene Fragen:</p>${list(finding.open_questions)}` : ''}${
    reviewText(finding)}${act ? reviewForms(finding) : ''}</article>`;
}

function itemPart({ position, damage_label: label, features, opinion, summary }, act) {
  const stated = features.filter((finding) => finding.stated), silent = features.filter((finding) => !finding.stated).map((finding) => finding.label);
  return `<h4>Nr. ${Number(position)}, ${escapeHtml(label)}</h4>
    ${summary.contradictions.length ? `<div class="notice">Widersprüche, bitte klären:${list(summary.contradictions)}</div>` : ''}
    <p>${escapeHtml(`Nach fester Regel mit diesen Merkmalen: ${summary.rule_label}${summary.coverages.length ? `, passend: ${summary.coverages.join(', ')}` : ''}.`)}${
    summary.missing.length ? ` ${escapeHtml(`Es fehlen: ${summary.missing.join(', ')}.`)}` : ''}</p>
    ${opinion ? opinionCard(opinion, act) : '<p>Keine Einschätzung der Deckung.</p>'}
    ${stated.map((finding) => featureCard(finding, act)).join('')}
    ${silent.length ? `<p>Nicht angegeben: ${escapeHtml(silent.join(', '))}</p>` : ''}`;
}

function runPart(run, act) {
  const state = `<p><span class="badge legal-agent-${BADGES[run.outcome]}">${escapeHtml(run.outcome_label)}</span> <span class="panel-copy">${
    escapeHtml(`${momentOf(run.finished_at)}, gestartet von ${run.recorded_by}, ${[...new Set([run.extraction_model, run.coverage_model])].filter(Boolean).join(' und ')}, ${run.ruleset}`)}</span></p>`;
  return `${state}${run.detail ? `<p>${escapeHtml(run.detail)}</p>` : ''}${run.erased ? '<p>Die Texte dieser Auswertung sind gelöscht.</p>' : ''}${
    run.outdated && !run.erased ? '<div class="notice">Veraltet: Die Angaben zum Schaden haben sich seitdem geändert.</div>' : ''}${run.items.map((item) => itemPart(item, act)).join('')}`;
}

export function analysisSection({ obstacle, may_act: act, waiting, ready, hint, run }) {
  const repeat = run && run.outcome === 'completed' && !run.outdated;
  const start = waiting ? `<p role="status">Die Auswertung läuft oder wartet.${ready ? '' : ` ${escapeHtml(hint)}`}</p>`
    : obstacle ? `<p>Keine Auswertung möglich: ${escapeHtml(obstacle)}</p>`
      : !ready ? `<p>Zurzeit keine Auswertung möglich: ${escapeHtml(hint)}</p>`
        : !act ? '<p>Auswerten kann, wer den Schaden in Prüfung hat.</p>'
          : repeat ? '' : `<form class="application-form" data-analysis-start><label class="check"><input type="checkbox" name="invented" required> Die Angaben in diesem Schaden sind erfunden</label>
      <button class="filter">${run ? 'Neu auswerten' : 'Auswerten'}</button></form>`;
  return `<h3>Auswertung mit KI</h3>${info('claim.analysis')}<p>Vorschläge für die Prüfung. Sie ändern nichts am Schaden, der Kunde sieht sie nicht.</p>
    <p role="alert" data-analysis-message></p>${start}${run ? runPart(run, act && !run.erased) : ''}`;
}

export function reviewBody(form) {
  const choice = form.get('choice'), id = Number(form.get('finding_id'));
  if (form.get('outcome') === 'accepted') return { finding_id: id, outcome: 'accepted' };
  return choice === '-' ? { finding_id: id, outcome: 'rejected', reason: form.get('reason') } : { finding_id: id, outcome: 'corrected', value: choice, reason: form.get('reason') };
}

export async function mountAnalysis(root, claimId) {
  const path = `/api/internal/claims/${encodeURIComponent(claimId)}/analysis`;
  let shown = '';
  function show({ analysis }) {
    if (!root.isConnected) return;
    const html = analysisSection(analysis);
    if (html !== shown) { root.innerHTML = html; shown = html; }  // Eine unveränderte Ansicht behält Eingaben.
    if (analysis.waiting) setTimeout(load, REFRESH);
  }
  async function load() {
    if (!root.isConnected) return;
    try { show(await request(path)); } catch (error) { root.innerHTML = `<h3>Auswertung mit KI</h3><p>${escapeHtml(error.message)}</p>`; shown = ''; }
  }
  root.addEventListener('submit', async (event) => {
    const form = event.target, starting = form.matches('[data-analysis-start]');
    if (!starting && !form.matches('[data-analysis-review]')) return;
    event.preventDefault();
    event.stopPropagation();
    const button = form.querySelector('button'), values = new FormData(form);
    button.disabled = true;
    try { show(await request(starting ? path : `${path}/reviews`, starting ? { invented: values.get('invented') === 'on' } : reviewBody(values))); } catch (error) {
      root.querySelector('[data-analysis-message]').textContent = error.message;
      button.disabled = false;
    }
  });
  await load();
}
