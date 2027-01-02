/** Schäden in der internen Steuerung: erfassen, Vertragszuordnung prüfen und Notizen führen. */
import { claimHeading, coverageText, decisionText, escapeHtml, handleForms, handleItems, isPositive, itemBodies, itemForm, itemList, kindOptions, outcomeText, reportBody, reportForm, request, statementList, supplementForm } from '../shared/claims.mjs';
import { basisText, caseSummary, fingerprintField, handleReasons, readReason, reasonPicker } from '../shared/case-preparation.mjs';
import { dialogueBody, dialogueSection, showDialogue } from '../shared/claim-dialogue.mjs';
import { dayOf, today } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';
import { claimConsentText } from '../shared/instant-decision.mjs';
import { fileSection, upload, uploadMessage } from '../shared/mailbox.mjs';
import { mountAnalysis } from './claim-analysis.mjs';
import { partyBody, partySection } from './recourse.mjs';
import { hintBody, smallClaimSection } from './small-claims.mjs';
import { deadlineBadges, defenceRows, defenceSection, proceedingBody, proceedingMessages } from './proceedings.mjs';

const BASE = '/api/internal/claims';
const policyField = '<label>Policen-ID <input name="policy_id" required autocomplete="off"></label>';

export const reserveText = (totals) => totals.length ? `Reserven aller Schäden: ${totals.map((sum) => `${sum.amount} ${sum.currency}`).join(', ')}` : '';

export function claimRows(claims, total) {
  if (!claims.length) return '<p>Kein Schaden gefunden.</p>';
  return claims.map((claim) => `<article class="application-card"><h3>${escapeHtml(claimHeading(claim))}</h3>
    <p>${escapeHtml([`Police ${claim.policy_id}`, outcomeText(claim), claim.reviewer && `Prüfung: ${claim.reviewer}`,
    claim.in_defence && 'Klage gegen den Kunden', claim.advance?.request && 'Abschlag verlangt', claim.new_information && 'Neue Angaben'].filter(Boolean).join(' · '))}</p>
    <button type="button" class="filter" data-open="${escapeHtml(claim.id)}">Schaden öffnen</button></article>`).join('')
    + (total > claims.length ? `<p>${total - claims.length} weitere Schäden. Bitte die Suche eingrenzen.</p>` : '');
}

function assignmentText(item) {
  return [`${dayOf(item.recorded_at)} von ${item.recorded_by}`, `Police ${item.policy_id}`, `Schadentag ${item.occurred_on}`,
    item.reason && `Begründung: ${item.reason}`].filter(Boolean).join(' · ');
}

const assessmentText = (item) => `Nr. ${item.position}, ${item.damage_label}, Tarif ${item.product_version}: ${coverageText(item)}`;

/** Befund der Zuordnungsregel oder einer Person mit allen Leistungen, die führende zuerst. */
export function findingText(item) {
  const { finding } = item;
  if (!finding || finding.outcome === 'not_covered' && finding.basis === 'contract') return '';
  const names = finding.coverages.map((entry) => entry.leading ? `${entry.title} (führend)` : entry.title).join(', ') || 'keine';
  const by = finding.basis === 'person' ? `festgelegt von ${finding.recorded_by}, Begründung: ${finding.reason}` : `Regel ${finding.ruleset}`;
  if (finding.outcome !== 'review') return `<br>${escapeHtml(`Leistungen: ${names}, ${by}`)}`;
  return `<div class="notice">${escapeHtml(`Zuordnung prüfen. Vorläufig: ${names}, ${by}.`)}<ul>${finding.reasons.map((reason) => `<li>${escapeHtml(reason)}</li>`).join('')}</ul></div>`;
}

/** Die führende Leistung trägt Entscheidung, Grenze und Zahlung. */
export function coverageForm(item, coverages) {
  const leading = item.finding?.coverages.find((entry) => entry.leading)?.coverage_id;
  const others = new Set((item.finding?.coverages || []).filter((entry) => !entry.leading).map((entry) => entry.coverage_id));
  return `<details${item.finding?.outcome === 'review' ? ' open' : ''}><summary>Leistungen zu Nr. ${Number(item.position)} festlegen</summary>
    <form class="application-form" data-claim="coverages"><input type="hidden" name="position" value="${Number(item.position)}"><input type="hidden" name="assessment_id" value="${Number(item.assessment_id)}">
    <label>Führende Leistung <select name="leading">${coverages.map((entry) => `<option value="${escapeHtml(entry.id)}"${entry.id === leading ? ' selected' : ''}>${escapeHtml(entry.title)}</option>`).join('')}
      <option value="">Keine Leistung deckt den Schaden</option></select></label>
    ${coverages.length > 1 ? `<fieldset class="choices"><legend>Außerdem gedeckt durch</legend>${coverages.map((entry) =>
    `<label><input type="checkbox" name="other" value="${escapeHtml(entry.id)}"${others.has(entry.id) ? ' checked' : ''}> ${escapeHtml(entry.title)}</label>`).join('')}</fieldset>` : ''}
    <label>Begründung <input name="reason" maxlength="1000" required></label><button class="primary-button">Zuordnung bestätigen</button></form></details>`;
}

export function coverageBody(form) {
  const leading = form.get('leading');
  return { position: Number(form.get('position')), assessment_id: Number(form.get('assessment_id')), reason: form.get('reason'),
    coverages: leading ? [leading, ...form.getAll('other').filter((id) => id !== leading)] : [] };
}

function internalItem(item) {
  return findingText(item) + (item.reserve ? `<br>${escapeHtml(`Reserve ${item.reserve.amount} ${item.reserve.currency}`)}` : '<br>Reserve entsteht mit dem nächsten Vorgang.')
    + (item.coverage_limit ? `<br>${escapeHtml(`Leistungsgrenze ${item.coverage_limit} ${item.currency}${item.deductible ? `, Selbstbeteiligung ${item.deductible} ${item.currency}` : ''}, Tarif ${item.product_version}`)}` : '')
    + (item.changed ? `<div class="notice">${escapeHtml(`Der Vertragsstand weicht inzwischen ab. Heute gilt: ${coverageText(item.changed)} Tarif ${item.changed.product_version}.`)}
      Bitte die Zuordnung prüfen und mit Begründung neu speichern.</div>` : '') + dialogueSection(item);
}

const outcomes = [['full', 'Leistung'], ['partial', 'Teilleistung'], ['rejected', 'Ablehnung'], ['closed', 'Ohne Entscheidung schließen']];

function decisionFields(item, preparation) {
  const options = outcomes.filter(([code]) => item.outcome === 'insured' || !['full', 'partial'].includes(code));
  return `<fieldset data-item><legend>Nr. ${Number(item.position)}, ${escapeHtml(item.damage_label)}</legend>
    <input type="hidden" name="position" value="${Number(item.position)}"><input type="hidden" name="assessment_id" value="${Number(item.assessment_id)}">
    <label>Entscheidung <select name="outcome"><option value="">${item.decision ? 'Unverändert' : 'Noch offen'}</option>${
    options.map(([code, label]) => `<option value="${code}">${label}</option>`).join('')}</select></label>
    <label>Betrag in EUR <input name="amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?"></label>
    ${options.some(([code]) => code === 'full') ? `<label>Zahlung an <select name="payee"><option value="">Später vorschlagen</option><option value="customer">Kunde</option><option value="claimant">Geschädigte Person</option></select></label>
    <label>Name der geschädigten Person <input name="payee_name" maxlength="200" value="${escapeHtml(item.claimant)}"></label>` : '<input type="hidden" name="payee" value=""><input type="hidden" name="payee_name" value="">'}
    ${reasonPicker(preparation, item.position, 'claim_decision')}</fieldset>`;
}

export function reviewSection(claim) {
  const history = claim.decisions.map((entry) => `<li>${escapeHtml(`${dayOf(entry.recorded_at)} von ${entry.recorded_by}, Nr. ${entry.position}: ${decisionText(entry)}`)}${
    entry.basis ? `<br><small>${escapeHtml(basisText(entry.basis))}</small>` : ''}</li>`);
  return `<h3>Prüfung und Entscheidung</h3>${info('claim.decision')}
    ${caseSummary(claim.preparation)}
    <p>${escapeHtml(claim.reviewer ? `Prüfung: ${claim.reviewer} seit ${dayOf(claim.reviewed_at)}` : 'Noch nicht in Prüfung.')}</p>
    <form class="application-form" data-claim="review"><button class="filter">${
    !claim.reviewer ? 'In Prüfung nehmen' : claim.new_information ? 'Neue Angaben geprüft' : 'Prüfung übernehmen'}</button></form>
    ${claim.reviewer && claim.coverages ? claim.items.map((item) => coverageForm(item, claim.coverages)).join('') : ''}
    ${claim.reviewer ? `<form class="application-form" data-claim="decisions">${fingerprintField(claim.preparation)}<div data-items>${
    claim.items.map((item) => decisionFields(item, claim.preparation)).join('')}</div>
      <button class="primary-button">Entscheidung speichern</button></form>` : ''}
    ${history.length ? `<h4>Verlauf der Entscheidungen</h4><ul>${history.join('')}</ul>` : ''}`;
}

/** Verlangen eines Abschlags nach § 14 Abs. 2 VVG: gewähren, ablehnen oder für den Kunden erfassen. */
export function advanceSection(claim) {
  const { advance } = claim;
  const history = claim.advance_requests.filter((entry) => entry.outcome).map((entry) => `<li>${escapeHtml(
    `${dayOf(entry.recorded_at)} verlangt, ${dayOf(entry.answered_at)} von ${entry.answered_by} ${entry.outcome === 'granted' ? 'gewährt' : `abgelehnt, ${entry.ground_label}`}: ${entry.reason}`)}</li>`);
  const past = history.length ? `<h4>Beantwortete Verlangen</h4><ul>${history.join('')}</ul>` : '';
  if (!advance?.from) return past && `<h3>Abschlag</h3>${past}`;
  const open = claim.items.filter((item) => item.outcome === 'insured' && !item.decision);
  const reason = (options) => reasonPicker(claim.preparation, 'advance', 'claim_advance_decision', { ...options, required: true });
  const id = `${fingerprintField(claim.preparation)}<input type="hidden" name="request_id" value="${Number(advance.request?.id)}">`;
  const state = advance.request ? `<div class="notice">Der Kunde hat am ${escapeHtml(dayOf(advance.request.recorded_at))} einen Abschlag verlangt. Er ist jetzt geschuldet, soweit ein Mindestbetrag feststeht und der Kunde die Verzögerung nicht verschuldet hat.</div>${
    claim.reviewer ? `<form class="application-form" data-claim="advance-decision/grant">${id}${open.map((item) => `<fieldset><legend>Nr. ${Number(item.position)}, ${escapeHtml(item.damage_label)}</legend>
      <input type="hidden" name="position" value="${Number(item.position)}"><input type="hidden" name="assessment_id" value="${Number(item.assessment_id)}">
      <label>Voraussichtlicher Mindestbetrag in EUR, gesamt <input name="amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?"></label></fieldset>`).join('')}${reason({ outcome: 'granted' })}
      <button class="primary-button">Abschlag gewähren</button></form>
    <form class="application-form" data-claim="advance-decision/refuse">${id}<label>Grund <select name="ground" required><option value="">Bitte wählen</option>${
    Object.entries(claim.advance_grounds).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('')}</select></label>${reason({ outcomes: Object.keys(claim.advance_grounds) })}
      <button class="filter">Abschlag ablehnen</button></form>` : '<p>Bitte den Schaden zuerst in Prüfung nehmen.</p>'}`
    : advance.possible ? '<form class="application-form" data-claim="advance-request"><p>Die Prüfung dauert länger als einen Monat. Der Kunde kann einen Abschlag verlangen.</p><button class="filter">Verlangen des Kunden erfassen</button></form>'
      : `<p>Der Kunde kann ab dem ${escapeHtml(advance.from)} einen Abschlag verlangen.</p>`;
  return `<h3>Abschlag</h3>${info('claim.advance')}${state}${past}`;
}

function advanceBody(action, form) {
  const answer = { request_id: Number(form.get('request_id')), preparation: form.get('preparation'), reason: readReason(form, 'advance') };
  if (action.endsWith('/refuse')) return { ...answer, outcome: 'refused', ground: form.get('ground') };
  const [assessments, amounts] = ['assessment_id', 'amount'].map((name) => form.getAll(name));
  return { ...answer, outcome: 'granted', items: form.getAll('position').map((position, index) => ({ position: Number(position),
    assessment_id: Number(assessments[index]), amount: amounts[index].trim().replace(',', '.') })).filter((item) => item.amount) };
}

export function claimView(claim, kinds) {
  const list = (items, empty) => items.length ? `<ul>${items.join('')}</ul>` : `<p>${empty}</p>`;
  return `<button type="button" class="filter" data-close>Zur Liste</button>
    <h2>${escapeHtml(claimHeading(claim))}</h2>
    <p>${escapeHtml(`Kunde: ${claim.customer_name} · Police ${claim.policy_id} · ${claim.channel === 'customer' ? 'im Portal gemeldet' : 'intern erfasst'}`)}</p>
    <p>${escapeHtml(outcomeText(claim))}${deadlineBadges(claim)}</p>
    <p><a href="#/injuries/${encodeURIComponent(claim.id)}">Großschaden, Renten, Gutachten und Gesundheitsakte</a></p>
    ${claim.instant_decision?.granted ? `<p>${escapeHtml(claimConsentText(claim.instant_decision))}</p>` : ''}
    <h3>Teilschäden</h3>${info('claim.items')}${itemList(claim.items, internalItem)}${itemForm(kinds)}
    <h3>Angaben des Kunden</h3>${statementList(claim.statements)}${supplementForm}
    ${fileSection(claim.attachments, 'internal')}
    <div data-analysis></div>
    ${smallClaimSection(claim)}
    ${reviewSection(claim)}
    ${advanceSection(claim)}
    ${paymentSection(claim)}
    ${partySection(claim)}
    ${defenceSection(claim)}
    <h3>Verlauf der Reserven</h3>${info('claim.reserve')}<p>Für Kunden nicht sichtbar.</p>${list(claim.reserves.map((entry) => `<li>${escapeHtml(
    `${dayOf(entry.recorded_at)}, Nr. ${entry.position}: ${entry.amount} ${entry.currency}, ${entry.basis_label}`)}</li>`), 'Noch keine Reserve.')}
    <h3>Vertragszuordnung</h3>${info('claim.assignment')}${list(claim.assignments.map((item) => `<li>${escapeHtml(assignmentText(item))}<ul>${
    item.items.map((entry) => `<li>${escapeHtml(assessmentText(entry))}</li>`).join('')}</ul></li>`))}
    <form class="application-form" data-claim="assignment">
      <label>Vertrag <select name="policy_id" required>${claim.policies.map((id) =>
    `<option${id === claim.policy_id ? ' selected' : ''}>${escapeHtml(id)}</option>`).join('')}</select></label>
      <label>Schadentag <input name="occurred_on" type="date" max="${today()}" value="${escapeHtml(claim.occurred_on)}" required></label>
      ${claim.items.map((item) => `<label>Schadenart Nr. ${Number(item.position)} <select name="kind-${Number(item.position)}" required>${
    kindOptions(kinds, item.damage_kind)}</select></label>`).join('')}
      <label>Begründung <input name="reason" maxlength="200" required></label>
      <button class="primary-button">Zuordnung speichern</button></form>
    <h3>Interne Notizen</h3><p>Für Kunden nicht sichtbar.</p>${list(claim.notes.map((item) =>
    `<li>${escapeHtml(`${dayOf(item.recorded_at)} von ${item.recorded_by}: `)}<span class="claim-text">${escapeHtml(item.content)}</span></li>`), 'Noch keine Notiz.')}
    <form class="application-form" data-claim="notes"><label>Notiz <textarea name="text" rows="3" maxlength="4000" required></textarea></label>
      <button class="primary-button">Notiz speichern</button></form>`;
}

function paymentText(entry) {
  return [`${entry.amount} ${entry.currency} an ${entry.recipient === 'claimant' ? entry.recipient_name : 'den Kunden'}`, entry.state_label,
    `vorgeschlagen von ${entry.proposed_by}`, entry.decided_by && `${entry.state === 'approved' ? 'freigegeben' : 'abgelehnt'} von ${entry.decided_by}`,
    entry.reason && `Begründung: ${entry.reason}`].filter(Boolean).join(' · ');
}

function openPayment(entry) {
  const action = `payments/${Number(entry.id)}`;
  return `<form class="application-form" data-claim="${action}/approve"><button class="primary-button">Zahlung freigeben</button></form>
    <form class="application-form" data-claim="${action}/reject"><label>Begründung der Ablehnung <input name="reason" maxlength="200" required></label>
      <button class="filter">Zahlung ablehnen</button></form>`;
}

export function paymentSection(claim) {
  const number = (item) => `<input type="hidden" name="position" value="${Number(item.position)}">`;
  const parts = claim.items.flatMap((item) => {
    const waiting = item.payments.some((entry) => entry.state === 'pending');
    const label = escapeHtml(`Nr. ${item.position}, ${item.damage_label}`);
    return [
      ...item.payments.map((entry) => `<li>${label}: ${escapeHtml(paymentText(entry))}${entry.state === 'pending' ? openPayment(entry) : ''}</li>`),
      isPositive(item.payable) && !waiting ? `<li>${label}: offen ${escapeHtml(`${item.payable} ${item.currency}`)}
        <form class="application-form" data-claim="payments">${number(item)}<input type="hidden" name="decision_id" value="${Number(item.decision_id)}">
          <label>Empfänger <select name="recipient"><option value="customer">Kunde</option><option value="claimant">Geschädigte Person</option></select></label>
          <label>Name der geschädigten Person <input name="recipient_name" maxlength="200" value="${escapeHtml(item.claimant)}"></label>
          <button class="primary-button">Zahlung vorschlagen</button></form></li>` : '',
      isPositive(item.reclaim) ? `<li>${label}: Rückforderung ${escapeHtml(`${item.reclaim} ${item.currency}`)}
        <form class="application-form" data-claim="repayments">${number(item)}<label>Eingegangene Rückzahlung in EUR <input name="amount" inputmode="decimal"
          pattern="[0-9]{1,9}([.,][0-9]{1,2})?" required></label><button class="primary-button">Rückzahlung buchen</button></form></li>` : '',
    ].filter(Boolean);
  });
  return `<h3>Zahlungen</h3>${info('claim.payment')}<p>Die Freigabe benötigt eine Person, die weder entschieden noch vorgeschlagen hat. Zusagen der Regel für kleine Schäden zahlt die App ohne Freigabe aus.</p>${
    parts.length ? `<ul>${parts.join('')}</ul>` : '<p>Keine Zahlung offen oder gebucht.</p>'}`;
}

export function advanceRows(requests) {
  return requests.length ? `<h3>Verlangte Abschläge</h3>${requests.map((entry) => `<p>${escapeHtml(`${entry.number}, verlangt am ${dayOf(entry.recorded_at)}`)}
    <button type="button" class="filter" data-open="${escapeHtml(entry.claim_id)}">Schaden öffnen</button></p>`).join('')}` : '';
}

export function pendingRows(payments) {
  return payments.length ? `<h3>Zahlungen zur Freigabe</h3>${payments.map((entry) => `<p>${escapeHtml(
    `${entry.number}, Teilschaden Nr. ${entry.position}: ${entry.amount} ${entry.currency}, vorgeschlagen von ${entry.proposed_by}`)}
    <button type="button" class="filter" data-open="${escapeHtml(entry.claim_id)}">Schaden öffnen</button></p>`).join('')}` : '';
}

/** Leere Teilschäden entfallen. Angaben ohne gewähltes Ergebnis gehen mit, damit der Server darauf hinweist. */
function decisionBodies(form) {
  const [assessments, chosen, amounts, payees, names] = ['assessment_id', 'outcome', 'amount', 'payee', 'payee_name'].map((name) => form.getAll(name));
  const payment = (index) => payees[index] && ['full', 'partial'].includes(chosen[index])
    && { payment: { recipient: payees[index], ...(payees[index] === 'claimant' && { recipient_name: (names[index] || '').trim() }) } };
  return form.getAll('position').map((position, index) => ({ position: Number(position), assessment_id: Number(assessments[index]),
    outcome: chosen[index], reason: readReason(form, position), ...(amounts[index].trim() && { amount: amounts[index].trim().replace(',', '.') }), ...payment(index) }))
    .filter((item) => item.outcome || item.amount || item.reason);
}

function paymentBody(form) {
  const recipient = form.get('recipient');
  return { position: Number(form.get('position')), decision_id: Number(form.get('decision_id')), recipient,
    ...(recipient === 'claimant' && { recipient_name: form.get('recipient_name').trim() }) };
}

export function claimBody(action, form) {
  if (action === 'report') return reportBody(form);
  if (action === 'items') return itemBodies(form)[0];
  if (action.startsWith('advance-decision')) return advanceBody(action, form);
  if (action === 'review' || action === 'advance-request' || action.endsWith('/approve')) return {};
  if (action.startsWith('dialogue')) return dialogueBody(form);
  if (action.startsWith('hints/')) return hintBody(form);
  if (action === 'parties') return partyBody(form);
  if (action === 'coverages') return coverageBody(form);
  if (action === 'payments') return paymentBody(form);
  if (action === 'repayments') return { position: Number(form.get('position')), amount: form.get('amount').trim().replace(',', '.') };
  if (action === 'decisions') return { items: decisionBodies(form), preparation: form.get('preparation') };
  const values = Object.fromEntries(form);
  if (action !== 'assignment') return values;
  const entries = Object.entries(values);
  return { ...Object.fromEntries(entries.filter(([name]) => !name.startsWith('kind-'))),
    damage_kinds: Object.fromEntries(entries.filter(([name]) => name.startsWith('kind-')).map(([name, value]) => [name.slice(5), value])) };
}

const messages = { parties: 'Beteiligter gespeichert.', hint: 'Auffälligkeit geklärt.', dialogue: 'Antwort gespeichert.', completion: 'Schadendialog abgeschlossen.', coverages: 'Zuordnung bestätigt.', items: 'Teilschaden gespeichert.', statements: 'Ergänzung gespeichert.', notes: 'Notiz gespeichert.', assignment: 'Zuordnung gespeichert.',
  review: 'Prüfung gespeichert.', decisions: 'Entscheidung gespeichert.', payments: 'Zahlung zur Freigabe vorgeschlagen.',
  'advance-request': 'Verlangen gespeichert.', grant: 'Abschlag gewährt. Bitte die Zahlung vorschlagen.', refuse: 'Ablehnung gespeichert.',
  approve: 'Zahlung freigegeben und gebucht.', reject: 'Zahlung abgelehnt.', repayments: 'Rückzahlung gebucht.' };

export async function mountClaims(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Schäden</h1><p>Meldungen erfassen, prüfen, je Teilschaden entscheiden und Zahlungen freigeben.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel" data-claim-view hidden></section>
    <div data-overview><section class="detail-panel"><h2>Gemeldete Schäden</h2>
      <form class="application-form" data-claim="search"><label>Schadennummer oder Policen-ID <input name="search" maxlength="200"></label>
        <button class="filter">Suchen</button></form><p data-reserves></p><div data-advances></div><div data-defences></div><div data-pending></div><div data-list></div></section>
      <section class="detail-panel"><h2>Schaden erfassen</h2><p>Der Schaden gehört dem Versicherungsnehmer am Schadentag.</p><div data-report></div></section></div>`;
  const find = (selector) => root.querySelector(selector);
  const status = find('[role="status"]'), view = find('[data-claim-view]'), overview = find('[data-overview]');
  let kinds = [], current = null, search = '';

  async function load() {
    const result = await request(BASE + (search ? '?search=' + encodeURIComponent(search) : ''));
    kinds = result.damage_kinds;
    find('[data-pending]').innerHTML = pendingRows(result.pending_payments);
    find('[data-advances]').innerHTML = advanceRows(result.advance_requests);
    find('[data-defences]').innerHTML = defenceRows(result.defences);
    find('[data-reserves]').textContent = reserveText(result.reserve_totals);
    find('[data-list]').innerHTML = claimRows(result.claims, result.total);
  }
  function show(claim) {
    current = claim;
    view.hidden = !claim;
    overview.hidden = Boolean(claim);
    view.innerHTML = claim ? claimView(claim, kinds) : '';
    if (claim) mountAnalysis(view.querySelector('[data-analysis]'), claim.id);
    window.scrollTo(0, 0);
  }

  root.addEventListener('click', async (event) => {
    const open = event.target.closest('[data-open]');
    if (!open && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (open) show((await request(`${BASE}/${open.dataset.open}`)).claim);
      else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; }
  });
  handleItems(root, () => kinds);
  handleReasons(view, () => current.preparation);
  handleForms(root, status, async (action, form, element) => {
    if (action === 'search') { search = form.get('search').trim(); status.textContent = ''; await load(); return; }
    if (action === 'attachments') {
      const file = await upload(`${BASE}/${current.id}/attachments`, form.get('file'));
      show((await request(`${BASE}/${current.id}`)).claim);
      status.textContent = uploadMessage(file);
      return;
    }
    const { path } = element.dataset;
    const { claim } = path ? await request(`/api/internal/${path}`, proceedingBody(action, Object.fromEntries(form)))
      : await request(action === 'report' ? BASE : `${BASE}/${current.id}/${action.startsWith('advance-decision') ? 'advance-decision' : action}`, claimBody(action, form));
    if (action === 'report') { element.reset(); element.querySelectorAll('[data-item]:not(:first-child)').forEach((item) => item.remove()); }
    show(claim);
    status.textContent = (path ? proceedingMessages[action] : messages[action.startsWith('hints/') ? 'hint' : action.split('/').pop()]) || `Schaden ${claim.number} erfasst.`;
    if (action.startsWith('dialogue')) showDialogue(view, form.get('position'));
  });
  try {
    await load();
    if (id) show((await request(`${BASE}/${encodeURIComponent(id)}`)).claim);
    find('[data-report]').innerHTML = reportForm(kinds, policyField);
  } catch (error) { status.textContent = error.message; }
}
