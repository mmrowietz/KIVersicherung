import test from 'node:test';
import assert from 'node:assert/strict';
import { decisionText, itemList, outcomeText, reportBody, reportForm, statementList } from '../webapp/shared/claims.mjs';
import { advanceSection as ownAdvance, ownClaim, policyChoice } from '../webapp/customer-portal/claims.mjs';
import { advanceRows, advanceSection as internalAdvance, claimBody, claimRows, claimView, coverageBody, coverageForm, findingText, paymentSection, pendingRows, reserveText, reviewSection } from '../webapp/internal-workspace/claims.mjs';
import { demandBody, demandSection } from '../webapp/customer-portal/claim-demand.mjs';
import { smallClaimSection } from '../webapp/internal-workspace/small-claims.mjs';
import { defenceRows, defenceSection, proceedingBody } from '../webapp/internal-workspace/proceedings.mjs';
import { coverageCheckText, dialogueSection } from '../webapp/shared/claim-dialogue.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const target = (key) => ({ key, label: 'Nr.', events: ['claim_decision', 'claim_advance_decision'], facts: [], questions: [], values: {}, choices: {}, suggestions: [] });
const preparation = { fingerprint: 'f1', facts: [], deadlines: [], questions: ['Es gibt neue Angaben.'], targets: ['1', '2', 'advance'].map(target), reasons: [] };
const kinds = [{ code: 'property_damage', label: 'Sachschaden' }, { code: 'key_loss', label: 'Schlüsselverlust' }];
const statement = { id: 1, kind: 'report', channel: 'customer', description: '<b>Vase</b>', location: 'Flur',
  recorded_at: '2026-12-24T10:00:00+00:00' };
const item = { id: 7, position: 1, damage_kind: 'property_damage', damage_label: 'Sachschaden', description: '<em>Vase</em>', claimant: null,
  estimated_amount: '80.00', outcome: 'insured', decision_reason: 'Schutz bestand.', product_version: 'demo-2',
  currency: 'EUR', payments: [], paid: '0.00', payable: '0.00', reclaim: '0.00' };
const refusedItem = { ...item, position: 2, outcome: 'not_insured', decision_reason: 'Nicht im Tarif.' };
const claim = { id: 'c1', number: 'SCH-2026-000001', policy_id: 'p1', occurred_on: '2026-12-01', items: [item], status: 'reported', status_label: 'Gemeldet',
  outcome: 'insured', recorded_at: statement.recorded_at, attachments: [] };
const internal = { ...claim, preparation, customer_name: 'Ada <i>', channel: 'customer', reviewer: null, reviews: [], decisions: [], advance_requests: [], reserves: [], statements: [statement], proceedings: [], proceeding_staff: [], proceeding_labels: { notes: {}, costs: {}, bases: {} },
  policies: ['p1', 'p2'], items: [{ ...item, coverage_limit: '10000000', currency: 'EUR', changed: null }], notes: [{ content: '<script>', recorded_by: 'anna', recorded_at: statement.recorded_at }],
  assignments: [{ ...claim, recorded_by: 'anna', reason: 'Tag <u>' }] };

test('claims are reachable in the portal and internally only', () => {
  assert.deepEqual(areaLocation('/kundenportal', '#/claims'), { area: 'customer', page: 'claims' });
  assert.deepEqual(areaLocation('/intern', '#/claims'), { area: 'internal', page: 'claims' });
  assert.equal(areaLocation('/technik', '#/claims').page, 'not-found');
});

test('report sends only filled optional fields and a decimal point', () => {
  const form = new FormData();
  for (const [name, value] of [['policy_id', 'p1'], ['occurred_on', '2026-12-01'], ['description', 'Weg'], ['location', ' '],
    ['damage_kind', 'key_loss'], ['item_description', 'Schlüssel'], ['claimant', ''], ['estimated_amount', '80,50'],
    ['damage_kind', 'property_damage'], ['item_description', 'Tür'], ['claimant', 'Nachbarin'], ['estimated_amount', '']]) form.append(name, value);
  assert.deepEqual(reportBody(form), { policy_id: 'p1', occurred_on: '2026-12-01', description: 'Weg', items: [
    { damage_kind: 'key_loss', description: 'Schlüssel', estimated_amount: '80.50' },
    { damage_kind: 'property_damage', description: 'Tür', claimant: 'Nachbarin' }] });
});

test('forms offer own contracts and the kinds of the line', () => {
  const html = reportForm(kinds, policyChoice([{ id: 'p"1', effective_at: '2026-01-01' }]));
  assert.match(html, /value="p&quot;1"/);
  assert.match(html, /Schlüsselverlust/);
});

test('customer text is escaped', () => {
  const html = statementList([statement]);
  assert.match(html, /&lt;b&gt;Vase/);
  assert.doesNotMatch(html, /<b>/);
  const items = itemList([item, refusedItem]);
  assert.match(items, /&lt;em&gt;Vase[^]*80\.00 EUR[^]*Nicht im Tarif/);
  assert.doesNotMatch(items, /<em>/);
});

test('customer card shows the result without a promise', () => {
  assert.match(ownClaim(claim), /keine Zusage/);
  assert.match(ownClaim(claim), /data-open/);
  const refused = ownClaim({ ...claim, outcome: 'not_insured', items: [refusedItem], statements: [statement] });
  assert.match(outcomeText({ outcome: 'partly_insured', items: [item, refusedItem] }), /Teilweise versichert, 2 Teilschäden/);
  assert.match(refused, /Nicht versichert/);
  assert.doesNotMatch(refused, /keine Zusage|data-open/);
});

test('internal view shows assignments, notes and a changed contract', () => {
  const html = claimView(internal, kinds);
  assert.doesNotMatch(html, /<script>|<u>|<i>|weicht inzwischen/);
  assert.match(html, /<option selected>p1/);
  assert.match(claimView({ ...internal, items: [{ ...item, changed: { outcome: 'not_insured', decision_reason: 'Ende.', product_version: 'demo-2' } }] }, kinds), /weicht inzwischen ab/);
});

test('assignment sends corrected kinds by item number', () => {
  const form = new FormData();
  for (const [name, value] of [['policy_id', 'p1'], ['kind-1', 'key_loss'], ['kind-2', 'property_damage'], ['reason', 'x']]) form.append(name, value);
  assert.deepEqual(claimBody('assignment', form), { policy_id: 'p1', reason: 'x', damage_kinds: { 1: 'key_loss', 2: 'property_damage' } });
});

const decision = { outcome: 'partial', label: 'Teilleistung', amount: '40.00', currency: 'EUR', reason: '<u>Zeitwert</u>', recorded_at: '2026-12-24T11:00:00+00:00' };

test('portal shows the decision instead of the missing promise', () => {
  const html = ownClaim({ ...claim, status: 'decided', items: [{ ...item, decision }], statements: [statement] });
  assert.match(html, /Teilleistung, 40\.00 EUR: &lt;u&gt;Zeitwert/);
  assert.match(html, /interne Freigabe/);
  assert.doesNotMatch(html, /keine Zusage|<u>/);
  assert.equal(decisionText({ ...decision, label: 'Ablehnung', amount: null }), 'Ablehnung: <u>Zeitwert</u>');
});

test('decisions need a review and offer benefits only with cover', () => {
  assert.doesNotMatch(reviewSection(internal), /data-claim="decisions"/);
  const reviewed = { ...internal, reviewer: 'anna', reviewed_at: '2026-12-24T10:00:00+00:00' };
  assert.match(reviewSection(reviewed), /value="full"/);
  const refused = reviewSection({ ...reviewed, new_information: true, items: [refusedItem], decisions: [{ ...decision, position: 1, recorded_by: 'anna' }] });
  assert.doesNotMatch(refused, /value="(full|partial)"|<u>/);
  assert.match(refused, /neue Angaben[^]*Neue Angaben geprüft[^]*Verlauf der Entscheidungen/);
});

test('empty items are skipped and incomplete decisions are sent for a hint', () => {
  const form = new FormData();
  for (const [name, value] of [['position', '1'], ['assessment_id', '7'], ['outcome', 'full'], ['amount', '80,50'], ['reason.1', 'claim-proven@2'], ['reason.1.field.evidence', ' Rechnung '],
    ['position', '2'], ['assessment_id', '8'], ['outcome', ''], ['amount', ''], ['reason.2', ''],
    ['position', '3'], ['assessment_id', '9'], ['outcome', 'rejected'], ['amount', ''], ['reason.3', 'free'], ['reason.3.text', ' Kein Schaden '], ['reason.3.missing', 'Kein Nachteil'],
    ['position', '4'], ['assessment_id', '10'], ['outcome', ''], ['amount', ''], ['reason.4', 'claim-unproven@1'], ['preparation', 'f1']]) form.append(name, value);
  assert.deepEqual(claimBody('decisions', form), { preparation: 'f1', items: [
    { position: 1, assessment_id: 7, outcome: 'full', reason: { code: 'claim-proven', version: 2, fields: { evidence: 'Rechnung' } }, amount: '80.50' },
    { position: 3, assessment_id: 9, outcome: 'rejected', reason: { code: null, text: 'Kein Schaden', missing: 'Kein Nachteil' } },
    { position: 4, assessment_id: 10, outcome: '', reason: { code: 'claim-unproven', version: 1, fields: {} } }] });
  assert.deepEqual(claimBody('review', new FormData()), {});
});

const payment = { id: 4, state: 'pending', state_label: 'Wartet auf Freigabe', amount: '40.00', currency: 'EUR', recipient: 'claimant',
  recipient_name: '<b>Nora</b>', proposed_by: 'anna', decided_by: null, reason: null };

test('payments offer exactly the possible next step', () => {
  const section = (values) => paymentSection({ ...internal, items: [{ ...item, decision_id: 9, ...values }] });
  assert.match(section({}), /Keine Zahlung/);
  assert.match(section({ payable: '40.00' }), /data-claim="payments"/);
  const waiting = section({ payable: '40.00', payments: [payment] });
  assert.match(waiting, /data-claim="payments\/4\/approve"[^]*data-claim="payments\/4\/reject"/);
  assert.doesNotMatch(waiting, /data-claim="payments"|<b>/);
  assert.match(section({ payments: [{ ...payment, state: 'approved', decided_by: 'bernd' }] }), /freigegeben von bernd/);
  const done = section({ paid: '40.00', reclaim: '10.00', payments: [{ ...payment, state: 'approved' }] });
  assert.match(done, /data-claim="repayments"/);
  assert.doesNotMatch(done, /approve/);
  assert.match(pendingRows([{ claim_id: 'c1', number: 'SCH-1', position: 1, amount: '40.00', currency: 'EUR', proposed_by: '<i>' }]), /SCH-1[^]*&lt;i&gt;/);
  assert.equal(pendingRows([]), '');
});

test('payment forms send numbers and the claimant only when chosen', () => {
  const form = (values) => { const data = new FormData(); Object.entries(values).forEach(([name, value]) => data.append(name, value)); return data; };
  const values = { position: '1', decision_id: '9', recipient: 'customer', recipient_name: 'Nora' };
  assert.deepEqual(claimBody('payments', form(values)), { position: 1, decision_id: 9, recipient: 'customer' });
  assert.deepEqual(claimBody('payments', form({ ...values, recipient: 'claimant' })), { position: 1, decision_id: 9, recipient: 'claimant', recipient_name: 'Nora' });
  assert.deepEqual(claimBody('payments/4/approve', form({})), {});
  assert.deepEqual(claimBody('payments/4/reject', form({ reason: 'x' })), { reason: 'x' });
  assert.deepEqual(claimBody('repayments', form({ position: '1', amount: '5,50' })), { position: 1, amount: '5.50' });
});

test('portal limits the missing promise to undecided items', () => {
  const html = ownClaim({ ...claim, status: 'in_review', items: [{ ...item, decision }, { ...item, position: 2 }], statements: [statement] });
  assert.match(html, /Zu Teilschäden ohne Entscheidung gibt es noch keine Zusage/);
});

test('portal shows paid and reclaimed amounts', () => {
  const html = ownClaim({ ...claim, status: 'decided', items: [{ ...item, decision, paid: '50.00', reclaim: '10.00' }], statements: [statement] });
  assert.match(html, /Gezahlt: 50\.00 EUR[^]*Rückforderung: 10\.00 EUR/);
  assert.doesNotMatch(html, /interne Freigabe/);
});

test('reserves are shown internally with their history', () => {
  const reserve = { amount: '1500.00', currency: 'EUR', basis_label: 'Geschätzt', position: 1, recorded_at: '2026-12-24T10:00:00+00:00' };
  assert.match(claimView({ ...internal, items: [{ ...item, reserve }], reserves: [reserve] }, kinds), /Reserve 1500\.00 EUR[^]*Nr\. 1: 1500\.00 EUR, Geschätzt/);
  assert.match(claimView(internal, kinds), /nächsten Vorgang/);
  assert.match(reserveText([{ amount: '2300.00', currency: 'EUR' }]), /2300\.00 EUR/);
  assert.equal(reserveText([]), '');
  assert.doesNotMatch(ownClaim({ ...claim, items: [{ ...item, reserve }], statements: [statement] }), /Reserve/);
});

test('list names claims that are not shown', () => {
  assert.match(claimRows([claim], 101), /100 weitere/);
  assert.match(claimRows([], 0), /Kein Schaden/);
});

const lawsuit = (more = {}) => ({ id: 'v1', number: 'VER-1', kind: 'defence', kind_label: 'Klage gegen den Kunden, 1. Instanz', body: '<b>Gericht', claimant: '<i>Vera', claimed_amount: '900.00', positions: [1], reference: null,
  subject: 'Zahlung', received_on: '2026-12-01', state: 'running', state_label: 'Läuft', outcome: null, outcome_label: null, amount: null, basis_label: null, assignee: null, reversal: false, parties: { claimant: 'Geschädigte Person' },
  results: { upheld: 'Anspruch zugesprochen' }, bases: {}, can_implement: false, can_appeal: false, deadlines: [], entries: [], costs: [], cost_total: '0.00', reserves: [{ amount: '3000.00', basis_label: 'pauschal' }], ...more });

test('Klagen gegen den Kunden lassen sich nur für versicherte Teilschäden aufnehmen', () => {
  const html = defenceSection({ ...internal, items: [{ ...item, claimant: '<i>Vera' }, refusedItem], proceedings: [lawsuit()] });
  assert.match(html, /Kläger: &lt;i&gt;Vera · Forderung 900.00 EUR · Teilschäden Nr. 1[^]*name="amount"[^]*data-path="claims\/c1\/proceedings"[^]*value="&lt;i&gt;Vera"[^]*name="positions.1" checked/);
  assert.doesNotMatch(html, /<i>|<b>|positions\.2/);
  assert.match(defenceSection({ ...internal, items: [refusedItem] }), /nur für Teilschäden mit Versicherungsschutz/);
  assert.match(claimView(internal, kinds), /Klagen gegen den Kunden/);
  assert.match(claimView(internal, kinds), /data-analysis[^]*Prüfung und Entscheidung/);
});

test('Umsetzung fragt die Leistung je betroffenem Teilschaden ab', () => {
  const second = { ...item, position: 2 }, show = (more, items = [item, second]) => defenceSection({ ...internal, items, proceedings: [lawsuit({ can_implement: true, results: {}, ...more })] });
  assert.match(show({ amount: '900.00' }), /insgesamt 900.00 EUR[^]*name="amounts.1"[^>]*value="900.00"/);
  assert.match(show({ amount: '900.00', positions: [1, 2] }), /name="amounts.1"[^>]*value=""[^]*name="amounts.2"/);
  assert.match(show({}), /keine Zahlung vor[^]*value="0"/);
  const lost = show({ amount: '900.00' }, [refusedItem]);
  assert.doesNotMatch(lost, /name="amounts/);
  assert.match(lost, /keine Zahlung|nicht möglich/);
});

test('Anfragen zur Abwehr enthalten Nummern und Beträge', () => {
  assert.deepEqual(proceedingBody('defence', { body: 'G', reference: '', claimed_amount: '9,50', 'positions.1': 'on', 'positions.3': 'on' }), { body: 'G', claimed_amount: '9.50', positions: [1, 3] });
  assert.deepEqual(proceedingBody('result', { outcome: 'upheld', amount: '9,50' }), { outcome: 'upheld', amount: '9.50' });
  assert.deepEqual(proceedingBody('result', { outcome: 'repelled', amount: ' ' }), { outcome: 'repelled' });
  assert.deepEqual(proceedingBody('implementation', { content: 'c', 'amounts.1': '9,50', 'amounts.2': '0' }), { content: 'c', amounts: { 1: '9.50', 2: '0' } });
  assert.deepEqual(proceedingBody('implementation', { content: 'c' }), { content: 'c' });
});

test('Klagen gegen Kunden stehen mit Fristen über der Liste', () => {
  const html = defenceRows([{ claim_id: 'c1', claim_number: 'SCH-1', number: 'VER-1', kind_label: 'Klage', body: '<b>Gericht', state_label: 'Läuft', assignee: null, deadline_alerts: [{ label: 'Freistellung', due_on: '2027-01-10', state: 'confirmed', overdue: false }] }]);
  assert.match(html, /niemand zuständig[^]*Freistellung 2027-01-10[^]*data-open="c1"/);
  assert.doesNotMatch(html, /<b>/);
  assert.equal(defenceRows([]), '');
  assert.match(claimRows([{ ...claim, in_defence: true }], 1), /Klage gegen den Kunden/);
});

test('Kunden sehen ihre Verteidigung und den Hinweis zu Gerichtspost', () => {
  const opened = { ...claim, statements: [statement], proceedings: [] };
  assert.match(ownClaim(opened), /Mahnbescheid[^]*sofort hier hoch/);
  assert.doesNotMatch(ownClaim(claim), /Mahnbescheid/);
  const html = ownClaim({ ...opened, in_defence: true, proceedings: [{ number: 'VER-1', kind_label: 'Klage gegen Sie, 1. Instanz', body: '<b>Gericht', reference: null, state: 'running', outcome_label: null }] });
  assert.match(html, /Wir verteidigen Sie[^]*<h3>Klage gegen Sie<\/h3>[^]*&lt;b&gt;Gericht · läuft/);
  assert.doesNotMatch(html, /mahnen wir|Mahnbescheid/);
});

test('dialogue asks one question, keeps corrections visible and escapes free text', () => {
  const question = { question: 'intent', text: 'Mit Absicht?', options: [{ code: 'yes', label: 'Ja' }, { code: 'no', label: 'Nein' }] };
  const said = (id, answer, content = null) => ({ id, kind: 'answer', question: 'intent', question_text: 'Mit Absicht?', answer, answer_text: answer, content });
  const dialogue = { available: true, status: 'open', notice: 'Freiwillig', next: null, questions: { intent: question }, entries: [said(1, 'yes', '<b>x</b>'), said(2, 'no')] };
  const html = dialogueSection({ position: 1, dialogue });
  assert.match(html, /&lt;b&gt;x/);
  assert.equal(html.match(/später geändert/g).length, 1);
  assert.match(html, /value="no" required checked/);
  assert.match(html, /Antworten abschicken/);
  assert.match(dialogueSection({ position: 1, dialogue: { ...dialogue, next: question, entries: [] } }), /Weiter/);
  assert.equal(dialogueSection({ position: 1, dialogue: { ...dialogue, available: false, entries: [] } }), '');
});

test('customers see assigned benefits, staff see the reasons', () => {
  assert.equal(coverageCheckText({ coverage_check: { outcome: 'review', label: 'Eine Person prüft', coverages: [] } }), 'Eine Person prüft.');
  assert.equal(coverageCheckText({ coverage_check: { outcome: 'not_covered', coverages: [] } }), '');
  const finding = { outcome: 'review', basis: 'dialogue', ruleset: 'r1', reasons: ['<i>offen'], coverages: [{ coverage_id: 'a', title: 'A', leading: 1 }, { coverage_id: 'b', title: 'B', leading: 0 }] };
  assert.match(findingText({ finding }), /A \(führend\), B[^]*&lt;i&gt;offen/);
  const form = coverageForm({ position: 1, assessment_id: 4, finding }, [{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }]);
  assert.match(form, /value="a" selected/);
  assert.match(form, /value="b" checked/);
  const data = new FormData();
  for (const [name, value] of [['position', '1'], ['assessment_id', '4'], ['leading', 'b'], ['other', 'a'], ['other', 'b'], ['reason', 'x']]) data.append(name, value);
  assert.deepEqual(coverageBody(data), { position: 1, assessment_id: 4, reason: 'x', coverages: ['b', 'a'] });
  data.set('leading', '');
  assert.deepEqual(coverageBody(data).coverages, []);
});

const waiting = { from: '2026-02-02', possible: false, request: null };
const asked = { ...waiting, request: { id: 7, recorded_at: '2026-02-03T10:00:00+00:00' } };

test('Kunden verlangen einen Abschlag erst nach einem Monat und nur einmal', () => {
  assert.equal(ownAdvance({ advance: { from: null } }), '');
  assert.match(ownAdvance({ advance: waiting }), /ab dem 2026-02-02/);
  assert.match(ownAdvance({ advance: { ...waiting, possible: true } }), /data-claim="advance-request"/);
  assert.doesNotMatch(ownAdvance({ advance: asked }), /<form/);
});

test('Ein verlangter Abschlag lässt sich nur in Prüfung gewähren oder ablehnen', () => {
  const claim = { ...internal, advance: asked, advance_grounds: { no_minimum: 'Kein <b>' }, items: [{ ...item, outcome: 'insured', decision: null }] };
  assert.doesNotMatch(internalAdvance(claim), /<form/);
  const html = internalAdvance({ ...claim, reviewer: 'anna', advance_requests: [{ outcome: 'refused', recorded_at: '2026-02-01T10:00:00+00:00',
    answered_at: '2026-02-02T10:00:00+00:00', answered_by: '<u>', ground_label: 'Grund', reason: 'Text' }] });
  assert.match(html, /advance-decision\/grant[^]*advance-decision\/refuse[^]*Kein &lt;b&gt;[^]*&lt;u&gt; abgelehnt/);
  assert.match(advanceRows([{ claim_id: 'c1', number: 'SCH-1', recorded_at: '2026-02-03T10:00:00+00:00' }]), /SCH-1/);
});

test('Ein gewährter Abschlag nennt nur Teilschäden mit Betrag', () => {
  const form = new FormData();
  for (const [name, value] of [['request_id', '7'], ['position', '1'], ['assessment_id', '3'], ['amount', '30,5'], ['position', '2'], ['assessment_id', '4'], ['amount', ''], ['preparation', 'f1'], ['reason.advance', 'advance-proven@1']]) form.append(name, value);
  assert.deepEqual(claimBody('advance-decision/grant', form), { request_id: 7, preparation: 'f1', reason: { code: 'advance-proven', version: 1, fields: {} }, outcome: 'granted', items: [{ position: 1, assessment_id: 3, amount: '30.5' }] });
  const refusal = new FormData();
  for (const [name, value] of [['request_id', '7'], ['ground', 'no_minimum'], ['preparation', 'f1'], ['reason.advance', '']]) refusal.append(name, value);
  assert.deepEqual(claimBody('advance-decision/refuse', refusal), { request_id: 7, preparation: 'f1', reason: null, outcome: 'refused', ground: 'no_minimum' });
});

const ownFile = { id: 'f<1', file_name: 'rechnung<b>.pdf', sender: 'customer', state: 'released', recorded_at: statement.recorded_at };
const demand = { assessments: { 1: 9 }, available: true, current: null, outdated: false, notice: { version: 'v1', lines: ['Freiwillig.', 'Eine <Regel>.'] },
  liability: { accepted: 'Ja', disputed: 'Nein' }, child: { no: 'Nein', yes: 'Ja' } };
const openClaim = { ...claim, statements: [statement], items: [{ ...item, claimant: 'Erika' }], attachments: [ownFile, { ...ownFile, id: 'f2', sender: 'insurer', file_name: 'fremd.pdf' }, { ...ownFile, id: 'f3', state: 'blocked', file_name: 'gesperrt.pdf' }], demand };
const answers = { recorded_at: statement.recorded_at, recipient: 'claimant', recipient_name: 'Erika', liability: 'accepted', child: 'no',
  items: [{ position: 1, amount: '180.00', currency: 'EUR', invoice_number: 'R-1', issuer: 'Glas <GmbH>', attachment_id: 'f<1' }] };

test('Kunden bestätigen ihre Forderung nur mit eigenem, geprüftem Beleg', () => {
  const html = demandSection(openClaim);
  assert.match(html, /data-claim="demand"[^]*value="Erika"/);
  assert.match(html, /name="assessment_id" value="9"/);
  assert.match(html, /rechnung&lt;b&gt;\.pdf/);
  assert.match(html, /Eine &lt;Regel&gt;/);
  assert.doesNotMatch(html, /fremd\.pdf|gesperrt\.pdf/);
  assert.doesNotMatch(html, / checked/);
  const without = demandSection({ ...openClaim, attachments: [] });
  assert.match(without, /Laden Sie zuerst/);
  assert.doesNotMatch(without, /<form/);
  assert.equal(demandSection({ ...openClaim, demand: { ...demand, available: false } }), '');
  assert.equal(demandSection({ ...openClaim, demand: undefined }), '');
});

test('Gespeicherte Angaben bleiben sichtbar, neue Angaben verlangen eine neue Bestätigung', () => {
  const saved = demandSection({ ...openClaim, demand: { ...demand, current: answers, outdated: true } });
  assert.match(saved, /Rechnung R-1 von Glas &lt;GmbH&gt;/);
  assert.match(saved, /noch einmal/);
  const decided = demandSection({ ...openClaim, demand: { ...demand, available: false, current: answers, outdated: true } });
  assert.match(decided, /180\.00 EUR/);
  assert.doesNotMatch(decided, /<form|noch einmal/);
});

test('Die Bestätigung sendet Nummern, Dezimalpunkt und den Namen nur für Geschädigte', () => {
  const form = new FormData();
  for (const [name, value] of Object.entries({ notice_version: 'v1', position: '1', assessment_id: '9', amount: '180,50', invoice_number: ' R-1 ', issuer: 'Glas', attachment_id: 'f1', recipient: 'claimant', recipient_name: ' Erika ',
    liability: 'accepted', child: 'no', course_confirmed: 'on' })) form.append(name, value);
  assert.deepEqual(demandBody(form), { items: [{ position: 1, assessment_id: 9, amount: '180.50', invoice_number: 'R-1', issuer: 'Glas', attachment_id: 'f1' }], recipient: 'claimant', recipient_name: 'Erika',
    course_confirmed: true, liability: 'accepted', child: 'no', notice_version: 'v1' });
  form.set('recipient', 'customer');
  form.delete('course_confirmed');
  assert.equal('recipient_name' in demandBody(form), false);
  assert.equal(demandBody(form).course_confirmed, false);
});

const small = { demand: answers, labels: { recipient: { claimant: 'Geschädigte Person' }, liability: { accepted: 'anerkannt' }, child: { no: 'Nein' } }, confirmations: 2, hidden: false,
  check: { stage: 'decision', outcome: 'person', ruleset: 'r1', recorded_at: statement.recorded_at, reasons: [{ code: 'x', text: 'Betrag über <500>' }] }, hint_outcomes: { confirmed: 'Trifft zu', dismissed: 'Harmlos' },
  hints: [{ id: 4, label: 'Dieselbe Rechnung', other_claim_id: 'c9', other_number: 'SCH-9', outcome: null }, { id: 5, label: 'Derselbe Tag', other_claim_id: 'c8', other_number: 'SCH-8', outcome: 'dismissed', outcome_label: 'Harmlos', reviewed_at: statement.recorded_at, reviewed_by: 'anna', reason: '<Umzug>' }] };

test('Mitarbeitende sehen Gründe und klären Auffälligkeiten nur während der Prüfung', () => {
  const html = smallClaimSection({ ...internal, reviewer: 'anna', small_claim: small });
  assert.match(html, /Betrag über &lt;500&gt;/);
  assert.match(html, /hints\/4\/review/);
  assert.doesNotMatch(html, /hints\/5\/review/);
  assert.match(html, /&lt;Umzug&gt;/);
  assert.match(html, /2\. Fassung/);
  assert.doesNotMatch(smallClaimSection({ ...internal, reviewer: null, small_claim: small }), /<form/);
  assert.equal(smallClaimSection({ ...internal, small_claim: { ...small, demand: null, hints: [] } }), '');
  const found = smallClaimSection({ ...internal, reviewer: 'anna', small_claim: { ...small, demand: null } });  // Der Tageslauf findet Hinweise auch ohne Forderung.
  assert.match(found, /Abgleich mit anderen Schäden[\s\S]*hints\/4\/review[\s\S]*name="hearing"/);
});

test('Das Ergebnis aus Stufe 1 bleibt bis zur Entscheidung verborgen', () => {
  const view = (more) => smallClaimSection({ ...internal, small_claim: { ...small, hints: [], ...more } });
  assert.match(view({ hidden: true, check: null }), /nach Ihrer Entscheidung/);
  assert.match(view({ check: { ...small.check, stage: 'comparison', outcome: 'grant', reasons: [] } }), /hätte voll zugesagt/);
  assert.match(view({ check: null }), /noch nicht geprüft/);
  const form = new FormData();
  form.append('outcome', 'dismissed'); form.append('reason', 'Umzug');
  assert.deepEqual(claimBody('hints/4/review', form), { outcome: 'dismissed', reason: 'Umzug' });
  form.append('hearing', ' Kein Zusammenhang ');
  assert.equal(claimBody('hints/4/review', form).hearing, 'Kein Zusammenhang');
});
