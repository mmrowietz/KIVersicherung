/** Kleine Schäden nach Regel in der Schadenakte: bestätigte Forderung, Ergebnis der Regel und Auffälligkeiten. */
import { escapeHtml } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';

function demandText({ demand, labels, confirmations }) {
  const facts = [`Empfänger: ${labels.recipient[demand.recipient]}${demand.recipient_name ? `, ${demand.recipient_name}` : ''}`,
    `Verantwortung: ${labels.liability[demand.liability]}`, `Kind beteiligt: ${labels.child[demand.child]}`,
    ...demand.items.map((item) => `Nr. ${item.position}: ${item.amount} ${item.currency}, Rechnung ${item.invoice_number} von ${item.issuer}`)];
  return `<p>Vom Kunden bestätigt am ${escapeHtml(dayOf(demand.recorded_at))}${confirmations > 1 ? `, ${Number(confirmations)}. Fassung` : ''}:</p><ul>${facts.map((fact) => `<li>${escapeHtml(fact)}</li>`).join('')}</ul>`;
}

function checkText({ check, hidden }) {
  if (hidden) return '<p>Die Regel hat zum Vergleich mitgerechnet. Ihr Ergebnis steht hier nach Ihrer Entscheidung.</p>';
  if (!check) return '<p>Die Regel hat den Schaden noch nicht geprüft.</p>';
  const trial = check.stage === 'comparison' ? 'Zum Vergleich mitgerechnet' : 'Geprüft', when = `${trial} am ${dayOf(check.recorded_at)}, Regel ${check.ruleset}`;
  return check.outcome === 'grant' ? `<p>${escapeHtml(`${when}: ${check.stage === 'comparison' ? 'Die Regel hätte voll zugesagt.' : 'Voll zugesagt.'}`)}</p>`
    : `<p>${escapeHtml(`${when}: Eine Person entscheidet, weil`)}</p><ul>${check.reasons.map((reason) => `<li>${escapeHtml(reason.text)}</li>`).join('')}</ul>`;
}

function hintRow(hint, outcomes, mayReview) {
  const text = `<strong>${escapeHtml(hint.label)}</strong>${hint.other_claim_id ? ` Anderer Schaden: <a href="#/claims/${escapeHtml(hint.other_claim_id)}">${escapeHtml(hint.other_number)}</a>` : ''}`;
  if (hint.outcome) return `<li>${text}<br>${escapeHtml(`${hint.outcome_label}, geprüft am ${dayOf(hint.reviewed_at)} von ${hint.reviewed_by}: ${hint.reason}${hint.hearing ? ` Anhörung: ${hint.hearing}` : ''}`)}</li>`;
  return `<li>${text}${mayReview ? `<form class="application-form" data-claim="hints/${Number(hint.id)}/review"><label>Ergebnis <select name="outcome" required><option value="">Bitte wählen</option>${
    Object.entries(outcomes).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('')}</select></label>
    <label>Begründung <input name="reason" maxlength="1000" required></label>
    <label>Was sagt der Kunde dazu? Nötig, wenn der Hinweis zutrifft. <textarea name="hearing" rows="2" maxlength="1000"></textarea></label><button class="filter">Auffälligkeit klären</button></form>` : ''}</li>`;
}

export function smallClaimSection(claim) {
  const data = claim.small_claim;
  if (!data || !(data.demand || data.hints.length)) return '';
  const hints = data.hints.length ? `<h4>Auffälligkeiten</h4><p>Eine Übereinstimmung ist kein Verdacht und kein Grund für eine Ablehnung. Solange eine offen ist, lässt sich nur die volle Leistung entscheiden. Für Kunden nicht sichtbar.${claim.reviewer ? '' : ' Klären kann sie, wer den Schaden prüft.'}</p>
    <ul>${data.hints.map((hint) => hintRow(hint, data.hint_outcomes, Boolean(claim.reviewer))).join('')}</ul>` : '';
  return data.demand ? `<h3>Bestätigte Forderung und Regel</h3>${info('claim.small_claim')}${demandText(data)}${checkText(data)}${hints}` : `<h3>Abgleich mit anderen Schäden</h3>${hints}`;
}

export function hintBody(form) {
  const hearing = (form.get('hearing') ?? '').trim();
  return { outcome: form.get('outcome'), reason: form.get('reason'), ...(hearing && { hearing }) };
}
