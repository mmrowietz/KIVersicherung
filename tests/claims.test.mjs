import test from 'node:test';
import assert from 'node:assert/strict';
import { itemList, outcomeText, reportBody, reportForm, statementList } from '../webapp/shared/claims.mjs';
import { ownClaim, policyChoice } from '../webapp/customer-portal/claims.mjs';
import { claimBody, claimRows, claimView } from '../webapp/internal-workspace/claims.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const kinds = [{ code: 'property_damage', label: 'Sachschaden' }, { code: 'key_loss', label: 'Schlüsselverlust' }];
const statement = { id: 1, kind: 'report', channel: 'customer', description: '<b>Vase</b>', location: 'Flur',
  recorded_at: '2026-12-24T10:00:00+00:00' };
const item = { id: 7, position: 1, damage_kind: 'property_damage', damage_label: 'Sachschaden', description: '<em>Vase</em>', claimant: null,
  estimated_amount: '80.00', outcome: 'insured', decision_reason: 'Schutz bestand.', product_version: 'demo-2' };
const refusedItem = { ...item, position: 2, outcome: 'not_insured', decision_reason: 'Nicht im Tarif.' };
const claim = { id: 'c1', number: 'SCH-2026-000001', policy_id: 'p1', occurred_on: '2026-12-01', items: [item], status_label: 'Gemeldet',
  outcome: 'insured', recorded_at: statement.recorded_at };
const internal = { ...claim, customer_name: 'Ada <i>', channel: 'customer', statements: [statement],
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

test('list names claims that are not shown', () => {
  assert.match(claimRows([claim], 101), /100 weitere/);
  assert.match(claimRows([], 0), /Kein Schaden/);
});
