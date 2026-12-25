/** Bewertung, Entscheidung, Rückfrage und Zwischenbescheid zu einem Einspruch. */
import { escapeHtml } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { contentField } from '../shared/disputes.mjs';
import { momentOf } from '../shared/mailbox.mjs';

const option = (value, label, chosen) => `<option value="${escapeHtml(value)}"${value === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`;
export const choices = (labels, chosen) => Object.entries(labels).map(([value, label]) => option(value, label, chosen)).join('');
export const choose = '<option value="">Bitte wählen</option>';
const provision = (source) => `<a href="#/legal/${encodeURIComponent(source.act)}/${encodeURIComponent(source.key)}">${escapeHtml(source.label)}</a>`;

function pointFields(point, results, known) {
  return `<fieldset data-item class="dispute-point"><legend>${escapeHtml(point.label)}</legend>
    ${point.evidence.length ? `<ul>${point.evidence.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul>` : '<p>Dazu sind keine Tatsachen gespeichert.</p>'}
    ${point.sources.length ? `<p>Rechtsgrundlage: ${point.sources.map(provision).join(', ')}</p>` : ''}
    <label>Ergebnis <select name="result:${escapeHtml(point.code)}" required>${choose}${choices(results, known?.result)}</select></label>
    <label>Beleg <textarea name="evidence:${escapeHtml(point.code)}" rows="2" maxlength="4000" required>${escapeHtml(known?.evidence ?? '')}</textarea></label></fieldset>`;
}

export function assessmentForm(item) {
  const last = item.assessments[0], known = Object.fromEntries((last?.points ?? []).map((point) => [point.code, point]));
  return `<form class="application-form" data-claim="assessment">
    <p class="scope-note">„Erfüllt“ heißt: Der Versicherer hat an diesem Punkt richtig gehandelt. Fehlt ein Nachweis, den er erbringen muss, ist der Punkt nicht erfüllt.</p>
    ${item.checklist.map((point) => pointFields(point, item.results, known[point.code])).join('')}
    <label>Zusammenfassung, nur intern <textarea name="summary" rows="3" maxlength="4000" required>${escapeHtml(last?.summary ?? '')}</textarea></label>
    <label>Aussichten des Kunden vor einer anderen Stelle <select name="prospects" required>${choose}${choices(item.prospects, last?.prospects)}</select></label>
    <label>Streitwert in EUR, falls bekannt <input name="amount" inputmode="decimal" maxlength="12" value="${escapeHtml(last?.amount ?? '')}"></label>
    <label>Empfehlung <select name="recommendation" required>${choose}${choices(item.outcomes, last?.recommendation)}</select></label>
    <button class="primary-button">Bewertung speichern</button></form>`;
}

const input = (label, name, attributes = '') => `<label>${label} <input name="remedy.${name}" ${attributes} required></label>`;
const dateInput = (label, name, value) => input(label, name, `type="date" value="${escapeHtml(value ?? '')}"`);

/** Felder je Abhilfe. ``values`` nennt den heutigen Stand. */
const FIELDS = {
  claim_decision: (values) => `<label>Neue Leistung <select name="remedy.outcome" required>${choices({ full: 'Volle Leistung', partial: 'Teilleistung' })}</select></label>
    ${input('Betrag in EUR', 'amount', 'inputmode="decimal" maxlength="12"')}
    <p class="scope-note">${escapeHtml(`Bisher ${values.decided ?? '0.00'} ${values.currency}, Leistungsgrenze ${values.limit ?? 'keine'}. Die Zahlung gibt danach eine zweite Person frei.`)}</p>`,
  claim_reassignment: (values) => `${input('Vertrag', 'policy_id', `value="${escapeHtml(values.policy_id)}" maxlength="60"`)}${dateInput('Schadentag', 'occurred_on', values.occurred_on)}
    <label>Schadenart <select name="remedy.damage_kind" required>${values.damage_kinds.map((kind) => option(kind.code, kind.label, values.damage_kind)).join('')}</select></label>`,
  withdraw_cancellation: (values) => `<p class="scope-note">${escapeHtml(`Hebt das Vertragsende zum ${values.effective_at} auf. Schäden seit diesem Tag werden neu geprüft.`)}</p>`,
  end_contract: (values) => dateInput('Vertragsende', 'effective_at', values.effective_at),
  accept_withdrawal: (values) => dateInput('Richtiger Eingangstag', 'received_on', values.received_on),
  reverse_adjustment: () => '<p class="scope-note">Berechnet spätere Vertragsstände ohne die Anpassung neu und gleicht den Beitrag aus.</p>',
  waiver: (values) => `<label>Rechnung <select name="remedy.invoice_id" required>${values.invoices.map((invoice) =>
    option(invoice.id, `${invoice.number}, berechnet ${invoice.amount} ${invoice.currency}`)).join('')}</select></label>${input('Verzicht in EUR', 'amount', 'inputmode="decimal" maxlength="12"')}`,
  dunning_hold: () => dateInput('Letzter Tag ohne Mahnung', 'last_day'),
  none: () => '<p class="scope-note">Führen Sie die Folge selbst aus und nennen Sie sie in der Erläuterung.</p>',
  reassess_application: () => '<p class="scope-note">Der Antrag wird nur angenommen, wenn die heutigen Regeln erfüllt sind.</p>',
  performed: (values) => `<label>Korrektur <select name="remedy.correction" required>${values.corrections.map((entry) => option(entry.id, `${entry.label}, ${entry.day}`)).join('')}</select></label>`,
};

/** Auswahl der Abhilfe mit ihren Feldern. */
export const remedyFields = (remedies, optional) => !remedies.length ? '' : `<label>Abhilfe <select name="remedy.kind"${optional ? '' : ' required'}>${optional ? '<option value="">Keine</option>' : choose}${
  remedies.map((entry) => option(entry.kind, entry.label)).join('')}</select></label>${
  remedies.map((entry) => `<fieldset data-item data-remedy="${escapeHtml(entry.kind)}" hidden disabled><legend>${escapeHtml(entry.label)}</legend>${FIELDS[entry.kind](entry.values)}</fieldset>`).join('')}`;

/** Zeigt nur die Felder der gewählten Abhilfe. Gesperrte Felder sendet der Browser nicht mit. */
export function toggleFields(form) {
  const { outcome, 'remedy.kind': remedy } = form.elements, rejected = outcome?.value === 'rejected';
  if (remedy) {
    remedy.disabled = rejected;
    remedy.closest('label').hidden = rejected;
    for (const part of form.querySelectorAll('[data-remedy]')) part.hidden = part.disabled = rejected || part.dataset.remedy !== remedy.value;
  }
  const agreement = form.querySelector('[data-agreement]');
  if (agreement) agreement.hidden = agreement.disabled = outcome.value !== 'settled';
}

export function decisionForm(item, channels) {
  const remedies = item.remedies, complaint = item.decision_kind === 'complaint';
  return `<form class="application-form" data-claim="decision" data-remedies><label>Ergebnis <select name="outcome" required>${choose}${choices(item.outcomes)}</select></label>
    ${remedies.length ? remedyFields(remedies, complaint)
    : complaint ? '' : '<p class="scope-note">Zurzeit ist keine Abhilfe ausführbar. Berichtigen Sie den Vorgang zuerst über die passende Funktion, dann lässt sie sich hier bestätigen.</p>'}
    <fieldset data-item data-agreement hidden disabled><legend>Zustimmung des Kunden</legend><label>Zugestimmt am <input name="agreed_on" type="date" max="${today()}" required></label>
      <label>Weg <select name="agreed_channel" required>${channels.map((entry) => option(entry.id, entry.label)).join('')}</select></label></fieldset>
    ${contentField('Begründung für den Kunden')}<label class="check"><input type="checkbox" required> Ergebnis, Abhilfe und Text sind geprüft. Die Antwort geht sofort an den Kunden und lässt sich nicht ändern.</label>
    <button class="primary-button">Entscheiden und antworten</button></form>`;
}

/** Baut die Anfrage aus den Feldern. Namen mit Präfix gehören zu einem Prüfpunkt oder zur Abhilfe. */
export function assessmentBody(fields) {
  const assessment = { points: {} };
  for (const [name, value] of Object.entries(fields)) {
    const [part, code] = name.split(':');
    if (code) (assessment.points[code] ??= {})[part] = value;
    else assessment[name] = value;
  }
  assessment.amount = assessment.amount?.trim() || null;
  return { assessment };
}

export function remedyBody(fields) {
  const body = {}, remedy = {};
  for (const [name, value] of Object.entries(fields)) {
    if (name.startsWith('remedy.')) remedy[name.slice(7)] = value;
    else body[name] = value;
  }
  return remedy.kind ? { ...body, remedy } : body;
}

export function assessmentHistory(item) {
  return item.assessments.map((entry, index) => `<details${index || item.decision_taken ? '' : ' open'}><summary>${
    escapeHtml(`Bewertung vom ${momentOf(entry.recorded_at)} von ${entry.recorded_by}: ${entry.recommendation_label}, Aussichten des Kunden ${entry.prospects_label.toLowerCase()}`)}</summary>
    <p class="claim-text">${escapeHtml(entry.summary)}</p>${entry.amount ? `<p>${escapeHtml(`Streitwert: ${entry.amount} EUR`)}</p>` : ''}
    <ul>${entry.points.map((point) => `<li><strong>${escapeHtml(point.result_label)}:</strong> ${escapeHtml(point.label)} <span class="claim-text">${escapeHtml(point.evidence)}</span></li>`).join('')}</ul></details>`).join('');
}

export function reviewSection(item, channels) {
  const decided = item.decision_taken, history = assessmentHistory(item);
  if (decided) {
    return `<h3>Entscheidung</h3><p>${escapeHtml([decided.outcome_label, decided.remedy_label && `Abhilfe: ${decided.remedy_label}`,
      decided.agreed_on && `Kunde stimmte am ${decided.agreed_on} zu`, `entschieden von ${decided.recorded_by}`].filter(Boolean).join(' · '))}</p>${history}`;
  }
  if (!item.checklist) return history && `<h3>Bewertungen</h3>${history}`;
  return `<h3>Bewertung</h3><p class="scope-note">Bewerten, entscheiden und nachfragen kann nur die zuständige Person.</p>${history}
    <details${item.assessments.length ? '' : ' open'}><summary>${item.assessments.length ? 'Neu bewerten' : 'Prüfpunkte bewerten'}</summary>${assessmentForm(item)}</details>
    <h3>Entscheidung</h3>${item.assessments.length ? decisionForm(item, channels) : '<p>Zuerst ist eine Bewertung nötig.</p>'}
    <h3>Rückfrage und Zwischenbescheid</h3><form class="application-form" data-claim="question">${contentField('Frage an den Kunden', 3)}<button class="filter">Frage senden</button></form>
    <details><summary>Antwort verschieben</summary><form class="application-form" data-claim="interim-notice"><label>Neuer Termin <input name="due_on" type="date" min="${today()}" required></label>
      ${contentField('Grund für den Kunden', 3)}<button class="filter">Zwischenbescheid senden</button></form></details>`;
}
