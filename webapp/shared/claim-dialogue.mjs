/** Schadendialog je Teilschaden: Fragen zu den Merkmalen der Leistungen, im Portal und bei der Aufnahme durch Mitarbeitende. */
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const text = (label) => `<label>${label} <textarea name="text" rows="2" maxlength="2000"></textarea></label>`;
const position = (item) => `<input type="hidden" name="position" value="${Number(item.position)}">`;

function questionFields(item, question, chosen, button) {
  return `${position(item)}
    <input type="hidden" name="question" value="${escapeHtml(question.question)}">
    <fieldset class="choices"><legend>${escapeHtml(question.text)}</legend>${question.options.map((option) =>
    `<label><input type="radio" name="answer" value="${escapeHtml(option.code)}" required${option.code === chosen ? ' checked' : ''}> ${escapeHtml(option.label)}</label>`).join('')}</fieldset>
    ${text('Möchten Sie das genauer beschreiben? (optional)')}<button class="primary-button">${button}</button>`;
}

/** Jede Antwort bleibt stehen, auch wenn sie später geändert wurde. */
function transcript(item, dialogue) {
  if (!dialogue.entries.length) return '';
  const last = new Map(dialogue.entries.filter((entry) => entry.kind === 'answer').map((entry) => [entry.question, entry.id]));
  return `<ul>${dialogue.entries.map((entry) => {
    const said = entry.content ? `<br><span class="claim-text">${escapeHtml(entry.content)}</span>` : '';
    if (entry.kind === 'completion') return `<li>Dialog abgeschlossen${said}</li>`;
    const valid = last.get(entry.question) === entry.id, question = dialogue.questions[entry.question];
    return `<li>${escapeHtml(entry.question_text)} <strong>${escapeHtml(entry.answer_text)}</strong>${valid ? '' : ' (später geändert)'}${said}${
      valid && question ? `<details><summary>Antwort ändern</summary><form data-element="portal.claim.dialogue_correction" class="application-form" data-claim="dialogue">${
        questionFields(item, question, entry.answer, 'Antwort ändern')}</form></details>` : ''}</li>`;
  }).join('')}</ul>`;
}

export function dialogueSection(item) {
  const dialogue = item.dialogue;
  if (!dialogue || !(dialogue.available || dialogue.entries.length)) return '';
  const next = !dialogue.available || dialogue.status === 'completed' && !dialogue.next ? ''
    : dialogue.next ? `<form data-element="portal.claim.dialogue_question" class="application-form" data-claim="dialogue">${questionFields(item, dialogue.next, null, 'Weiter')}</form>`
      : `<form data-element="portal.claim.dialogue_completion" class="application-form" data-claim="dialogue/completion">${position(item)}
        <p>Bitte prüfen Sie Ihre Antworten.</p>${text('Möchten Sie noch etwas ergänzen? (optional)')}<button class="primary-button">Antworten abschicken</button></form>`;
  const open = dialogue.status === 'open';
  return `<details data-dialogue="${Number(item.position)}"${open ? ' open' : ''}><summary>${
    dialogue.status === 'none' ? 'Fragen zum Schaden beantworten' : open ? 'Fragen zum Schaden, noch nicht abgeschickt' : 'Ihre Antworten zum Schaden'}</summary>
    ${dialogue.notice ? `<p data-element="portal.claim.dialogue_notice">${escapeHtml(dialogue.notice)}</p>` : ''}${transcript(item, dialogue)}${next}</details>`;
}

/** Was der Kunde über die Zuordnung erfährt. */
export function coverageCheckText(item) {
  const check = item.coverage_check;
  if (!check || check.outcome === 'not_covered') return '';
  return check.outcome === 'review' ? `${check.label}.` : `Leistung: ${check.coverages.join(', ')}`;
}

export const dialogueBody = (form) => ({ position: Number(form.get('position')),
  ...(form.get('question') && { question: form.get('question'), answer: form.get('answer') }), ...(form.get('text')?.trim() && { text: form.get('text') }) });

/** Zeigt nach einer Antwort die nächste Frage, ohne an den Seitenanfang zu springen. */
export function showDialogue(root, itemPosition) {
  const section = root.querySelector(`[data-dialogue="${Number(itemPosition)}"]`);
  if (!section) return;
  section.open = true;
  const target = section.querySelector(':scope > form input[type="radio"], :scope > form textarea') || section.querySelector('summary');
  target.focus();
}
