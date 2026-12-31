/** Einordnung eines Anliegens: Hinweise der festen Regel und der KI mit Textstelle, Entscheidung einer Person, Start der KI und Entwurf einer Antwort. */
import { escapeHtml } from '../shared/claims.mjs';
import { momentOf } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';

const origin = (mark) => mark.origin === 'rule' ? 'feste Regel' : `KI, Sicherheit laut Modell: ${mark.confidence}`;

const markRow = (mark) => `<li><strong>${escapeHtml(mark.label)}</strong>${mark.urgent ? ' <span class="badge urgent-mark">Eilig</span>' : ''}: „<span class="claim-text">${escapeHtml(mark.quote)}</span>“ <span class="panel-copy">${escapeHtml(origin(mark))}</span></li>`;

function reviewPart({ review }) {
  if (!review) return '';
  return `<p>${escapeHtml(`Eingeordnet von ${review.recorded_by} am ${momentOf(review.recorded_at)}${review.current ? '' : '. Seitdem hat der Kunde geschrieben'}`)}</p>
    <ul>${review.matters.map((matter) => `<li><strong>${escapeHtml(matter.label)}</strong>: ${escapeHtml(matter.step)}</li>`).join('')}</ul>${review.reason ? `<p>${escapeHtml(`Begründung: ${review.reason}`)}</p>` : ''}`;
}

function reviewForm({ choices, marks, reason_needed: needed }) {
  const hinted = new Set(marks.map((mark) => mark.matter));
  return `<form class="application-form" data-claim="review"><fieldset><legend>Was will der Kunde?</legend>${choices.map((choice) =>
    `<label class="check"><input type="checkbox" name="matters" value="${escapeHtml(choice.code)}"${hinted.has(choice.code) ? ' checked' : ''}> ${escapeHtml(choice.label)}</label>`).join('')}</fieldset>
    <label>Begründung${needed.length ? ', nötig wenn ein eiliger Hinweis nicht zutrifft' : ', freiwillig'} <textarea name="reason" rows="2" maxlength="2000"></textarea></label>
    <button class="primary-button">Einordnung speichern</button></form>`;
}

function readingPart({ reading, obstacle, run }, status) {
  const last = run ? `<p class="panel-copy">${escapeHtml(`Letzter Lauf: ${run.outcome_label}, ${run.model}, ${momentOf(run.finished_at)}${run.detail ? `. ${run.detail}` : ''}`)}</p>` : '';
  if (reading) return `${last}<p>Die KI liest die Nachricht. ${escapeHtml(status?.ready === false ? status.hint : 'Das Ergebnis erscheint von selbst.')}</p>`;
  if (obstacle) return `${last}<p>${escapeHtml(`Keine Einordnung mit KI: ${obstacle}`)}</p>`;
  if (!status?.ready) return `${last}<p>${escapeHtml(`Zurzeit keine Einordnung mit KI: ${status?.hint || 'Der Stand ist nicht bekannt.'}`)}</p>`;
  return `${last}<form class="application-form" data-claim="triage"><label class="check"><input type="checkbox" name="invented" required> Die Angaben in diesem Anliegen sind erfunden</label>
    <button class="filter">Mit KI einordnen</button></form>`;
}

function draftPart({ answer }) {
  if (!answer?.current || answer.sent) return '';
  return `<div class="notice"><p>${escapeHtml(`Nicht automatisch beantwortet: ${answer.refusal}`)}</p>${answer.content
    ? `<p class="claim-text" data-draft>${escapeHtml(answer.content)}</p><button type="button" data-take-draft>Entwurf übernehmen</button>` : ''}</div>`;
}

/** `status` sagt, ob gerade eine KI einordnen kann, siehe `/api/internal/readings`. */
export function triageSection(item, status) {
  const { triage } = item, waiting = item.state === 'waiting';
  if (!triage || !waiting && !triage.review) return '';
  return `<h3>Einordnung</h3>${info('mailbox.triage')}
    ${item.unclassified ? '<p><strong>Bitte zuerst einordnen. Vorher sind Antwort und Abschluss nicht möglich.</strong></p>' : ''}
    ${triage.marks.length ? `<ul>${triage.marks.map(markRow).join('')}</ul>` : waiting ? '<p>Die feste Regel hat nichts gefunden. Bitte trotzdem die ganze Nachricht lesen.</p>' : ''}
    ${waiting && triage.files ? '<p>Dateien liest weder die Regel noch die KI. Bitte öffnen.</p>' : ''}
    ${triage.received_on && waiting ? `<p>${escapeHtml(`Für Fristen zählt der Eingang am ${triage.received_on}.`)}</p>` : ''}
    ${reviewPart(triage)}${waiting && !triage.review?.current ? reviewForm(triage) : waiting ? `<details><summary>Einordnung ändern</summary>${reviewForm(triage)}</details>` : ''}
    ${waiting ? readingPart(triage, status) + draftPart(triage) : ''}`;
}

export const reviewBody = (form) => ({ matters: form.getAll('matters'), reason: form.get('reason') });
