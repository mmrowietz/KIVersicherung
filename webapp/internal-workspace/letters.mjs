/** Schreiben zu einem Verfahren: Text erfassen, jede mögliche Frist eintragen oder verwerfen und die Prüfung abschließen. */
import { escapeHtml } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';

const form = (action, path, body, button, kind = 'filter') => `<form class="application-form" data-claim="${action}" data-path="${escapeHtml(path)}">${body}<button class="${kind}">${button}</button></form>`;
const day = (label, name) => `<label>${label} <input name="${name}" type="date" value="${today()}" max="${today()}" required></label>`;
const fold = (title, body) => `<details><summary>${title}</summary>${body}</details>`;

/** Text des Schreibens, jede Stelle hervorgehoben. */
export function marked(text, findings) {
  let html = '', at = 0;
  for (const { start, length } of findings) {
    if (start < at) continue;
    html += `${escapeHtml(text.slice(at, start))}<mark>${escapeHtml(text.slice(start, start + length))}</mark>`;
    at = start + length;
  }
  return html + escapeHtml(text.slice(at));
}

function findingItem(finding, path, closed) {
  const { proposal, check } = finding, id = `<input type="hidden" name="finding_id" value="${Number(finding.id)}">`;
  const facts = [finding.code_label, !finding.needs_check ? '' : finding.due_on ? `letzter Tag nach Regel: ${finding.due_on}` : 'Tag bitte am Original feststellen', proposal && `KI: ${proposal.kind} „${proposal.label}“, Sicherheit ${proposal.confidence}`];
  const done = check ? `<br>${escapeHtml(`${check.outcome_label}, ${check.recorded_by}${check.reason ? `: ${check.reason}` : ''}`)}` : finding.needs_check ? '' : '<br>Liegt vor der Zustellung, keine Frist.';
  const act = closed || check || !finding.needs_check ? '' : form('letter-adopt', `${path}/deadlines`, `${id}<label>Bezeichnung <input name="label" maxlength="200" value="${escapeHtml(proposal?.label ?? '')}" required></label>
      <label>Letzter Tag, am Original geprüft <input name="due_on" type="date" value="${escapeHtml(finding.due_on ?? '')}" required></label>`, 'Als Frist eintragen', 'primary-button')
    + fold('Keine Frist', form('letter-dismiss', `${path}/dismissals`, `${id}<label>Grund <input name="reason" maxlength="2000" required></label>`, 'Verwerfen'));
  return `<li><strong>„${escapeHtml(finding.quote)}“</strong> <span class="panel-copy">${escapeHtml(facts.filter(Boolean).join(' · '))}</span>${done}${act}</li>`;
}

function readingPart(letter, path, file) {
  const last = letter.run ? `<p class="panel-copy">${escapeHtml(`KI: ${letter.run.outcome_label}, ${letter.run.model}${letter.run.detail ? `. ${letter.run.detail}` : ''}`)}</p>` : '';
  if (letter.reading) return `${last}<p>Die KI liest das Schreiben. <button type="button" class="filter" data-open="${escapeHtml(file)}">Ergebnis laden</button></p>`;
  if (letter.obstacle) return `${last}<p>${escapeHtml(letter.obstacle)}</p>`;
  return last + fold('Mit KI auslesen', form('letter-reading', `${path}/reading`, '<label class="check"><input type="checkbox" name="invented" required> Die Angaben in diesem Schreiben sind erfunden</label>', 'Fristen und Aktenzeichen benennen'));
}

function letterItem(letter, item, file) {
  const path = `proceeding-letters/${Number(letter.id)}`, { closed } = letter;
  const body = `<p>${escapeHtml(`Eingang ${letter.received_on}, zugestellt ${letter.served_on}, erfasst von ${letter.recorded_by}`)}</p>
    <p class="claim-text letter-text">${marked(letter.content, letter.findings)}</p>
    ${letter.reference && letter.reference !== item.reference ? `<p>${escapeHtml(`Aktenzeichen laut KI: ${letter.reference}. Bitte prüfen und unter „Eintrag hinzufügen“ speichern.`)}</p>` : ''}
    ${letter.findings.length ? `<ul class="letter-findings">${letter.findings.map((finding) => findingItem(finding, path, closed)).join('')}</ul>` : '<p>Die feste Regel hat keine mögliche Frist gefunden. Bitte das Schreiben selbst lesen.</p>'}
    ${closed ? '' : `${readingPart(letter, path, file)}${letter.pending ? `<p>${escapeHtml(`Noch zu prüfen: ${letter.pending}`)}</p>`
    : form('letter-close', `${path}/closure`, '<label class="check"><input type="checkbox" required> Ich habe das ganze Schreiben gelesen, alle Fristen sind eingetragen</label>', 'Prüfung abschließen', 'primary-button')}`}`;
  const title = escapeHtml(`Schreiben von ${letter.sender}: ${closed ? `geprüft von ${closed.recorded_by}` : 'Fristen nicht geprüft'}`);
  return closed ? fold(title, body) : `<h5>${title}</h5>${body}`;
}

/** `file` ist die Nummer der geöffneten Akte. */
export function letterSection(item, file) {
  const letters = item.letters ?? [];
  if (item.state === 'ended' && !letters.length) return '';
  return `<h4>Schreiben</h4>${info('proceeding.letter')}${letters.map((letter) => letterItem(letter, item, file)).join('') || '<p>Kein Schreiben erfasst.</p>'}
    ${item.state === 'ended' ? '' : fold('Schreiben erfassen', form('letter', `proceedings/${item.id}/letters`, `<label>Absender <input name="sender" maxlength="200" value="${escapeHtml(item.body)}" required></label>${
    day('Eingegangen am', 'received_on')}${day('Zugestellt am, laut Umschlag oder Vermerk', 'served_on')}<label>Text des Schreibens <textarea name="content" rows="8" maxlength="20000" required></textarea></label>`, 'Schreiben speichern', 'primary-button'))}`;
}

/** Angaben der Formulare zu Schreiben, `null` bei anderen Formularen. */
export function letterBody(action, fields) {
  if (action === 'letter-reading') return { invented: fields.invented === 'on' };
  if (action === 'letter-close') return {};
  return ['letter-adopt', 'letter-dismiss'].includes(action) ? { ...fields, finding_id: Number(fields.finding_id) } : null;
}

export const letterMessages = {
  letter: 'Schreiben gespeichert. Bitte jede mögliche Frist prüfen.', 'letter-adopt': 'Frist eingetragen. Sie gilt erst nach der Bestätigung durch eine zweite Person.', 'letter-dismiss': 'Als keine Frist gespeichert.',
  'letter-close': 'Schreiben geprüft.', 'letter-reading': 'Die KI liest das Schreiben.',
};
