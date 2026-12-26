import assert from 'node:assert/strict';
import test from 'node:test';
import { proceedingBody, proceedingView } from '../webapp/internal-workspace/proceedings.mjs';
import { proposalForm, recoveryBody, recoveryLists, recoveryRow, recoveryView, statementView } from '../webapp/internal-workspace/recoveries.mjs';
import { accountText } from '../webapp/payments-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const ROUTES = { payment_order: 'Mahnbescheid beantragen', recovery: 'Klage erheben' };
const part = { key: 'charge:r1', label: 'Rechnung RE-1', due: '2026-10-01', open: '50.38' };
const entry = { policy_id: 'KIV-1', customer_id: 'k1', claim_id: null, claim_number: null, customer_name: 'Ada <b>', total: '50.38', currency: 'EUR', items: [part] };
const summary = { id: 'f1', number: 'FOR-2026-000001', policy_id: 'KIV-1', claim_id: null, route_label: ROUTES.payment_order, amount: '50.38', currency: 'EUR', state: 'open', state_label: 'Wartet auf Freigabe',
  recorded_by: 'anna', recorded_at: '2026-12-26T10:00:00+00:00', customer_name: 'Ada <b>', proceeding: null, proceeding_state: null, assignee: null, deadline_alerts: [] };
const labels = { kinds: {}, notes: { other: 'Notiz' }, costs: { court: 'Gericht' }, bases: { final: 'Rechtskräftig' } };
const file = { ...summary, route: 'payment_order', reason: 'Nicht <i>gezahlt', decisions: [], open: '40.38', residence: '10115 Teststadt', proceedings: [], continuation: null, proceeding_staff: ['bernd'],
  proceeding_labels: labels, items: [{ position: 1, label: 'Rechnung RE-1', due_date: '2026-10-01', amount: '50.38', open: '40.38', currency: 'EUR' }] };
const proceeding = { id: 'v1', number: 'VER-2026-000001', kind: 'recovery', kind_label: 'Klage des Versicherers, 1. Instanz', body: 'Amtsgericht Teststadt', venue: 'Amtsgericht Teststadt', subject: 'Beitrag',
  claimed_amount: '50.38', filed: { 1: '50.38' }, received_on: '2026-12-26', state: 'effective', state_label: 'Umsetzung nötig', outcome: 'partly_upheld', outcome_label: 'Teilweise', amount: '20.00',
  assignee: 'bernd', deadlines: [], entries: [], costs: [], cost_total: '0.00', reserves: [{ amount: '3000.00', basis_label: 'pauschal' }], results: {}, bases: {}, parties: {}, needs_amount: ['partly_upheld'],
  can_implement: true, can_appeal: false };

test('page belongs to the internal area only', () => {
  assert.equal(areaLocation('/intern', '#/recoveries').page, 'recoveries');
  assert.equal(areaLocation('/kundenportal', '#/recoveries').page, 'not-found');
});

test('lists show receivables, matters and the number of hidden ones', () => {
  const html = recoveryLists({ receivables: [entry], running: [summary], finished: [], total: 3, routes: ROUTES });
  for (const text of ['Beiträge zu Vertrag KIV-1', 'offen 50.38 EUR', 'Ada &lt;b&gt;', 'FOR-2026-000001', '2 ältere Fälle']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /<b>/);
  assert.match(recoveryLists({ receivables: [], running: [], finished: [], total: 0, routes: ROUTES }), /keine Forderung durchsetzbar/);
  assert.match(recoveryRow({ ...summary, proceeding: 'VER-1', proceeding_state: 'Läuft' }), /VER-1: Läuft · niemand zuständig/);
});

test('a proposal names receivables but never an amount', () => {
  const html = proposalForm(entry, entry.items, ROUTES);
  assert.doesNotMatch(html, /name="(amount|claim_id|previous_id)"/);
  assert.match(html, /<option value="recovery">/);
  assert.match(proposalForm({ ...entry, previous_id: 'v1' }, entry.items, { recovery: 'Klage' }), /type="hidden" name="route" value="recovery"/);
  assert.deepEqual(recoveryBody('proposal', { policy_id: 'KIV-1', route: 'recovery', 'items.charge:r1': 'on', reason: 'x' }), { policy_id: 'KIV-1', route: 'recovery', reason: 'x', items: ['charge:r1'] });
});

test('the file offers only the next step', () => {
  const open = recoveryView(file);
  assert.match(open, /data-claim="approval"/);
  assert.doesNotMatch(open, /data-claim="filing"|<i>/);
  const approved = recoveryView({ ...file, state: 'approved', decisions: [{ outcome: 'approved', reason: null, recorded_by: 'bernd', recorded_at: '2026-12-26T10:00:00+00:00' }] });
  assert.match(approved, /Zurzeit wohnt er in 10115 Teststadt/);
  assert.match(approved, /name="venue"/);
  assert.doesNotMatch(approved, /data-claim="approval"/);
  assert.doesNotMatch(recoveryView({ ...file, state: 'approved', route: 'recovery' }), /name="venue"/);
  assert.doesNotMatch(recoveryView({ ...file, state: 'rejected' }), /<form/);
  assert.match(recoveryView({ ...file, state: 'filed', continuation: { previous_id: 'v1', items: [part] } }), /name="previous_id" value="v1"/);
  assert.deepEqual(recoveryBody('filing', { body: 'Gericht', reference: ' ' }), { body: 'Gericht' });
});

test('own proceedings show the waiver of the rest per receivable', () => {
  const html = proceedingView(proceeding, file);
  for (const text of ['eingereicht 2026-12-26', 'Dem Versicherer stehen 20.00 EUR zu.', 'name="amounts.1"', 'value="20.00"']) assert.ok(html.includes(text), text);
  const lost = proceedingView({ ...proceeding, outcome: 'repelled', amount: null }, file);
  assert.match(lost, /Dem Versicherer steht nichts zu/);
  assert.doesNotMatch(lost, /amounts\./);
  const order = proceedingView({ ...proceeding, kind: 'payment_order', body: 'Mahngericht', state: 'decided', can_implement: false, can_appeal: true, parties: { customer: 'Kunde' }, needs_amount: [] }, file);
  assert.match(order, /Gericht am Wohnsitz: Amtsgericht Teststadt/);
  assert.match(order, /Klageverfahren eröffnen/);
  assert.deepEqual(proceedingBody('implementation', { content: 'x', 'amounts.1': '20,00' }), { content: 'x', amounts: { 1: '20.00' } });
});

test('customers see filed proceedings in their account', () => {
  const account = { currency: 'EUR', billed: '50.38', paid: '0.00', balance: '50.38', overdue: '50.38', credit: '0.00', invoices: [], payments: [] };
  const own = { kind_label: 'Unser Mahnbescheid gegen Sie', body: 'Mahngericht', reference: 'M 1/26', received_on: '2026-12-26', claimed_amount: '50.38', amount: null, state: 'running', outcome_label: null, decided_on: null };
  assert.match(accountText({ ...account, recoveries: [own] }), /Unser Mahnbescheid gegen Sie, Mahngericht · Aktenzeichen M 1\/26 · eingereicht 2026-12-26 · über 50\.38 EUR ohne Zinsen und Kosten · läuft/);
  assert.match(accountText({ ...account, recoveries: [{ ...own, state: 'ended', outcome_label: 'Einigung', decided_on: '2027-01-05', amount: '20.00' }] }), /Ergebnis vom 2027-01-05: Einigung, 20\.00 EUR/);
  assert.doesNotMatch(accountText({ ...account, recoveries: [] }), /Gerichtliche Verfahren/);
});

test('statement and limitation are shown, an expired claim warns at filing', () => {
  const statement = { until: '2026-12-26', principal: '50.38', interest: '1.20', court_fee: '120.00', court_fee_credit: '38.00', total: '171.58', rate: '6.52', daily_interest: '0.0090', rate_known: false,
    items: [{ position: 1, interest_from: '2026-06-01', interest: '1.20' }, { position: 2, interest_from: null, interest: '0.00' }] };
  const html = statementView({ statement, currency: 'EUR' });
  for (const text of ['1.20 EUR', 'davon 38.00 EUR schon', 'Zinsen ab 2026-06-01', 'erst ab der Zustellung', '§ 367 BGB', 'letzten bekannten']) assert.ok(html.includes(text), text);
  assert.equal(statementView(file), '');
  const items = (state, warn) => [{ ...file.items[0], limitation: { state, warn, label: 'verjährt <x>' } }];
  const expired = recoveryView({ ...file, state: 'approved', items: items('expired', true) });
  assert.match(expired, /verjährt &lt;x&gt;[^]*nach der Berechnung verjährt[^]*trotz der berechneten Verjährung/);
  assert.doesNotMatch(recoveryView({ ...file, state: 'approved', items: items('running', false) }), /trotz der berechneten/);
  assert.match(proposalForm(entry, [{ ...part, limitation: { warn: false, label: 'verjährt nach dem 2029-12-31' } }], ROUTES), /offen 50\.38 EUR, verjährt nach dem 2029-12-31/);
});
