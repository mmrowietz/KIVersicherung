import assert from 'node:assert/strict';
import test from 'node:test';
import { caseRow, caseView, hintFacts, overviewView, partyBody, partySection, recourseRequest } from '../webapp/internal-workspace/recourse.mjs';
import { partyBody as ownBody, partySection as ownSection } from '../webapp/customer-portal/claim-parties.mjs';
import { proposalForm, receivableCard, recoveryBody, recoveryRow } from '../webapp/internal-workspace/recoveries.mjs';
import { parseRoute } from '../webapp/navigation.mjs';

const BAD = '<img src=x onerror=alert(1)>', AT = '2027-01-02T10:00:00+00:00';
const form = (entries) => { const data = new FormData(); Object.entries(entries).forEach(([name, value]) => data.append(name, value)); return data; };
const labels = { kinds: { person: 'Privatperson', company: 'Unternehmen' }, relations: { none: 'Keine', household: 'Haushalt' }, liable: { yes: 'Ja', no: 'Nein' } };
const party = { id: 7, root_id: 3, kind: 'person', kind_label: 'Privatperson', name: BAD, street: null, postal_code: null, city: null, relation: 'none', relation_label: 'Keine', liable: 'yes', liable_label: 'Ja', facts: BAD,
  channel: 'customer', recorded_by: 'ada', recorded_at: AT, versions: 2 };
const entry = (more = {}) => ({ id: 5, number: 'RUE-2027-000001', claim_id: 'c-1', claim_number: 'SCH-1', policy_id: 'KIV-1', state: 'open', state_label: 'Zu prüfen', amount: null, due_on: null, remaining: '0.00', currency: 'EUR', changed: false,
  claimed: false, party_name: BAD, limitation: { warn: false, label: 'verjährt nach dem 2030-12-31' }, occurred_on: '2026-12-01', paid: '200.00', party, decisions: [], answers: [], receipts: [], reasons: [BAD],
  proposal: { share: 50, amount: '100.00', customer_part: false, contested: false }, answer_outcomes: { accepted: 'Anerkannt' }, receipt_kinds: { payment: 'Zahlung', waiver: 'Verzicht' }, ...more });
const demanded = { state: 'demanded', state_label: 'Gefordert', amount: '100.00', remaining: '100.00', due_on: '2099-01-01' };
const fact = (more = {}) => ({ kind: 'same_day', label: 'Derselbe Tag', text: 'Text', active: true, alarm: false, reviewed: 20, harmless: 19, reviewed_since: 20, harmless_since: 19, last: null, ...more });
const rules = { count: 20, share: 90 };

test('the address names a case', () => {
  assert.deepEqual(parseRoute('#/recourse'), { page: 'recourse' });
  assert.deepEqual(parseRoute('#/recourse/5'), { page: 'recourse', id: '5' });
  assert.equal(parseRoute('#/recourse/x').page, 'not-found');
});

test('only the legal role sees demand, drop and waiver', () => {
  const other = caseView(entry(demanded), false), legal = caseView(entry(demanded), true);
  assert.doesNotMatch(other, /data-claim="(?:demand|drop)"|Verzicht<\/option>/);
  assert.match(other, /data-claim="answer"[\s\S]*data-claim="receipts"/);
  assert.match(legal, /data-claim="demand"[\s\S]*Verzicht<\/option>[\s\S]*data-claim="drop"/);
  assert.doesNotMatch(caseView(entry(), true), /data-claim="(?:answer|receipts)"/);
  assert.doesNotMatch(caseView(entry({ state: 'dropped' }), true), /<form/);
  assert.doesNotMatch(caseView(entry({ ...demanded, claimed: true }), true), /data-claim="(?:demand|drop)"|Verzicht<\/option>/);
});

test('the priority of the customer needs a confirmation only when it matters', () => {
  assert.doesNotMatch(caseView(entry(), true), /customer_first/);
  assert.match(caseView(entry({ proposal: { ...entry().proposal, customer_part: true } }), true), /name="customer_first" required/);
});

test('texts from outside never become markup', () => {
  const decisions = [{ recorded_at: AT, recorded_by: 'bernd', kind: 'demand', amount: '1', currency: 'EUR', share: 50, paid: '2', due_on: '2027-02-01', reason: BAD, letter: BAD }];
  const html = [caseView(entry({ decisions, answers: [{ received_on: '2027-01-02', outcome_label: 'Bestritten', recorded_by: 'anna', content: BAD }], receipts: [{ recorded_at: AT, recorded_by: 'a', kind_label: 'Zahlung', amount: '1', currency: 'EUR', reason: BAD }] }), true),
    caseRow(entry()), hintFacts({ facts: [fact({ last: { recorded_at: AT, recorded_by: 'lena', reason: BAD } })], rules }, true),
    partySection({ recourse: { ...labels, parties: [party], cases: [], check: { recorded_at: AT, paid: '1', ruleset: 'v', reasons: [BAD] } } }),
    ownSection({ third_parties: { ...labels, parties: [party] } })].join('');
  assert.doesNotMatch(html, /<img/);
});

test('facts with many false alarms ask the management', () => {
  assert.doesNotMatch(hintFacts({ facts: [fact({ alarm: true })], rules }, false), /<form/);
  assert.match(hintFacts({ facts: [fact({ alarm: true })], rules }, true), /Viele Fehlalarme[\s\S]*hint\/off[\s\S]*hint\/on/);
  assert.doesNotMatch(hintFacts({ facts: [fact()], rules }, true), /hint\/on/);
  assert.match(hintFacts({ facts: [fact({ active: false })], rules }, true), /Abgeschaltet[\s\S]*hint\/on/);
});

test('the overview names missing parties and older cases', () => {
  const html = overviewView({ running: [entry()], finished: [], total: 3, missing: [{ claim_id: 'c-2', number: 'SCH-2' }], hints: { facts: [], rules }, can_switch: false });
  assert.match(html, /#\/claims\/c-2/);
  assert.match(html, /2 ältere Fälle/);
});

test('requests carry the expected values', () => {
  assert.deepEqual(recourseRequest('demand', form({ share: '40', reason: 'Grund' }), '5'), ['/api/internal/recourse/5/demand', { share: 40, customer_first: false, reason: 'Grund' }]);
  assert.equal(recourseRequest('demand', form({ share: '40', reason: 'x', customer_first: 'on' }), '5')[1].customer_first, true);
  assert.deepEqual(recourseRequest('receipts', form({ kind: 'payment', amount: ' 12,50 ', reason: 'x' }), '5')[1], { kind: 'payment', amount: '12.50', reason: 'x' });
  assert.deepEqual(recourseRequest('hint/off', form({ kind: 'same_day', reason: 'x' })), ['/api/internal/recourse/hints/same_day', { active: false, reason: 'x' }]);
  const values = { kind: 'person', name: ' Dora ', relation: 'none', liable: 'yes', facts: 'Leiter', street: '', postal_code: '', city: '' };
  assert.deepEqual(partyBody(form({ ...values, party_id: '3' })), { kind: 'person', name: 'Dora', relation: 'none', liable: 'yes', facts: 'Leiter', street: null, postal_code: null, city: null, party_id: 3 });
  assert.equal('party_id' in partyBody(form(values)), false);
  assert.deepEqual(Object.keys(ownBody(form(values))).sort(), ['city', 'facts', 'kind', 'name', 'postal_code', 'relation', 'street']);  // Über die Mithaftung urteilt der Kunde nicht.
});

test('a recourse goes to court against the third party', () => {
  const owner = { policy_id: 'KIV-1', customer_id: 'k1', claim_id: 'c-1', claim_number: 'SCH-1', recourse_id: 5, customer_name: 'Dora', total: '100.00', currency: 'EUR', items: [] };
  assert.match(proposalForm(owner, [], { recovery: 'Klage' }), /name="recourse_id" value="5"/);
  assert.match(receivableCard(owner, { recovery: 'Klage' }), /Rückgriff zu Schaden SCH-1/);
  assert.equal(recoveryBody('proposal', { recourse_id: '5', 'items.recourse:5': 'on' }).recourse_id, 5);
  assert.match(recoveryRow({ ...owner, number: 'F-1', route_label: 'Klage', amount: '100.00', id: 'x' }), /Rückgriff bei einem Dritten/);
});

test('the portal shows nothing without data', () => assert.equal(ownSection({}), ''));
