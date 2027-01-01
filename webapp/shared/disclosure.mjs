/** Angaben zum Risiko im Vertrag: Anhörung, Kündigung nach einer Anpassung und Meldung, dass das Risiko weggefallen ist. */
import { escapeHtml } from './claims.mjs';

const NAMES = { birth_date: 'Geburtsdatum', family: 'Familienstand', children: 'Kinderzahl' };
const FAMILY = { Single: 'Single', Couple: 'Paar' };
export const REASONS = { abroad: 'Ich verlege meinen Wohnsitz dauerhaft ins Ausland', other: 'Ein anderer Grund' };

export const factsText = (facts) => Object.entries(facts).map(([name, value]) => `${NAMES[name] ?? name}: ${FAMILY[value] ?? value}`).join(', ');

/** Felder einer Stellungnahme, im Portal und bei Mitarbeitenden gleich. */
export function answerFields({ positions, max_text: max }) {
  return `<label>Trifft die Feststellung zu? <select name="position">${Object.entries(positions).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('')}</select></label>
    <label>Stellungnahme <textarea name="content" rows="4" maxlength="${Number(max)}"></textarea></label>
    <button class="primary-button">Stellungnahme speichern</button>`;
}

export function hearingNotice(policy) {
  if (!policy.disclosure_answer_until) return '';
  return `<p data-hearing-notice><strong>Bitte nehmen Sie Stellung:</strong> Wir haben eine Frage zu Ihren Angaben. Antworten Sie bis einschließlich ${escapeHtml(policy.disclosure_answer_until)} unter „Fragen zu Ihren Angaben“.</p>`;
}

export function ownCases(data) {
  if (!data.cases.length) return '<p>Zu Ihren Angaben gibt es keine offenen Fragen.</p>';
  return data.cases.map((item) => `<section><h4>${escapeHtml(item.kind_label)}</h4>
    <dl><dt>Bisher im Vertrag</dt><dd>${escapeHtml(factsText(item.stated))}</dd><dt>Unser Kenntnisstand</dt><dd>${escapeHtml(factsText(item.actual))}</dd>
      <dt>Woher wir das wissen</dt><dd class="claim-text">${escapeHtml(item.evidence)}</dd>
      <dt>Jahresbeitrag</dt><dd>${item.insurable ? `${escapeHtml(item.premium_before)} ${escapeHtml(item.currency)} bisher, ${escapeHtml(item.premium_after)} ${escapeHtml(item.currency)} mit der neuen Angabe` : 'Mit dieser Angabe bieten wir den Tarif nicht an.'}</dd></dl>
    ${item.answers.map((answer) => `<p class="claim-text">${escapeHtml(`Stellungnahme vom ${answer.effective_at}: ${data.positions[answer.position]}${answer.content ? '. ' + answer.content : ''}`)}</p>`).join('')}
    ${item.open ? `<p>Entschieden ist noch nichts. Zeit für Ihre Antwort haben Sie bis einschließlich ${escapeHtml(item.answer_until)}.</p>
      <form data-element="portal.policy.disclosure_answer_form" class="application-form" data-disclosure-answer="${Number(item.id)}">${answerFields(data)}</form>`
    : `<p>${escapeHtml(`Ergebnis: ${item.outcome_label}. Einzelheiten stehen in unserem Schreiben.`)}</p>`}</section>`).join('');
}

export function adjustmentNotice(right) {
  if (!right) return '';
  return `<details><summary>Wegen der Vertragsanpassung kündigen</summary>
      <p>Der Beitrag ist durch die Anpassung um mehr als 10 Prozent gestiegen. Bis einschließlich ${escapeHtml(right.terminable_until)} können Sie deshalb ohne Frist kündigen.</p>
      <form data-element="portal.policy.disclosure_termination_form" class="application-form" data-action="disclosure-termination">
        <label><input type="checkbox" required> Ab dem ${escapeHtml(right.contract_day)} besteht kein Versicherungsschutz mehr</label>
        <button class="primary-button">Kündigung bestätigen</button></form></details>`;
}

export function riskEndForms(day) {
  return `<details><summary>Risiko weggefallen oder doppelt versichert</summary>
      <form data-element="portal.policy.risk_lapsed_form" class="application-form" data-action="risk-end" data-kind="risk_lapsed">
        <h4>Das versicherte Risiko ist weggefallen</h4>
        <label>Grund <select name="reason">${Object.entries(REASONS).map(([code, label]) => `<option value="${code}">${escapeHtml(label)}</option>`).join('')}</select></label>
        <label>Ab wann? <input name="lapsed_on" type="date" value="${escapeHtml(day)}" required></label>
        <p class="scope-note">Der Vertrag endet an diesem Tag, frühestens mit Ablauf von heute. Bis dahin zahlen Sie den Beitrag.</p>
        <button class="primary-button">Meldung senden</button></form>
      <form data-element="portal.policy.double_insurance_form" class="application-form" data-action="risk-end" data-kind="double_insurance">
        <h4>Ich war schon anders versichert</h4>
        <label>Anderer Versicherer <input name="insurer" maxlength="160" required></label>
        <label>Beginn des anderen Vertrags <input name="other_start" type="date" required></label>
        <label><input type="checkbox" name="unaware"> Beim Abschluss wusste ich nichts von der doppelten Versicherung</label>
        <p class="scope-note">Begann der andere Vertrag früher, endet unser Vertrag mit Ablauf von heute.</p>
        <button class="primary-button">Meldung senden</button></form></details>`;
}

/** Inhalt der Meldung zu einem Formular. */
export function riskEndRequest(kind, values) {
  return { kind, facts: kind === 'risk_lapsed' ? { reason: values.get('reason'), lapsed_on: values.get('lapsed_on') }
    : { insurer: values.get('insurer'), other_start: values.get('other_start'), unaware: values.has('unaware') } };
}

export const riskEndMessage = ({ outcome, reason, contract_day: day }) =>
  outcome === 'accepted' ? `Gespeichert. Ab dem ${day} besteht kein Vertrag mehr. Die Bestätigung liegt bei den Dokumenten.` : `Der Vertrag läuft weiter. ${reason}`;
