import test from 'node:test';
import assert from 'node:assert/strict';
import { reportBody, reportForm, statementList } from '../webapp/shared/claims.mjs';
import { ownClaim, policyChoice } from '../webapp/customer-portal/claims.mjs';
import { claimRows, claimView } from '../webapp/internal-workspace/claims.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const kinds = [{ code: 'property_damage', label: 'Sachschaden' }, { code: 'key_loss', label: 'Schlüsselverlust' }];
const statement = { id: 1, kind: 'report', channel: 'customer', description: '<b>Vase</b>', location: 'Flur', claimant: null,
  estimated_amount: '80.00', recorded_at: '2026-12-24T10:00:00+00:00' };
const claim = { id: 'c1', number: 'SCH-2026-000001', policy_id: 'p1', occurred_on: '2026-12-01', damage_kind: 'property_damage',
  damage_label: 'Sachschaden', status_label: 'Gemeldet', outcome: 'insured', decision_reason: 'Schutz bestand.', recorded_at: statement.recorded_at };
const internal = { ...claim, customer_name: 'Ada <i>', channel: 'customer', coverage_limit: '10000000', currency: 'EUR', statements: [statement],
  policies: ['p1', 'p2'], changed: null, notes: [{ content: '<script>', recorded_by: 'anna', recorded_at: statement.recorded_at }],
  assignments: [{ ...claim, product_version: 'demo-2', recorded_by: 'anna', reason: 'Tag <u>' }] };

test('claims are reachable in the portal and internally only', () => {
  assert.deepEqual(areaLocation('/kundenportal', '#/claims'), { area: 'customer', page: 'claims' });
  assert.deepEqual(areaLocation('/intern', '#/claims'), { area: 'internal', page: 'claims' });
  assert.equal(areaLocation('/technik', '#/claims').page, 'not-found');
});

test('report sends only filled optional fields and a decimal point', () => {
  const form = new Map([['policy_id', 'p1'], ['occurred_on', '2026-12-01'], ['damage_kind', 'key_loss'], ['description', 'Weg'],
    ['location', ' '], ['claimant', ''], ['estimated_amount', '80,50']]);
  assert.deepEqual(reportBody(form), { policy_id: 'p1', occurred_on: '2026-12-01', damage_kind: 'key_loss', description: 'Weg', estimated_amount: '80.50' });
});

test('forms offer own contracts and the kinds of the line', () => {
  const html = reportForm(kinds, policyChoice([{ id: 'p"1', effective_at: '2026-01-01' }]));
  assert.match(html, /value="p&quot;1"/);
  assert.match(html, /Schlüsselverlust/);
});

test('customer text is escaped', () => {
  const html = statementList([statement]);
  assert.match(html, /&lt;b&gt;Vase/);
  assert.match(html, /80\.00 EUR/);
  assert.doesNotMatch(html, /<b>/);
});

test('customer card shows the result without a promise', () => {
  assert.match(ownClaim(claim), /keine Zusage/);
  assert.match(ownClaim(claim), /data-open/);
  const refused = ownClaim({ ...claim, outcome: 'not_insured', statements: [statement] });
  assert.match(refused, /Nicht versichert/);
  assert.doesNotMatch(refused, /keine Zusage|data-open/);
});

test('internal view shows assignments, notes and a changed contract', () => {
  const html = claimView(internal, kinds);
  assert.doesNotMatch(html, /<script>|<u>|<i>|weicht inzwischen/);
  assert.match(html, /<option selected>p1/);
  assert.match(claimView({ ...internal, changed: { outcome: 'not_insured', decision_reason: 'Ende.', product_version: 'demo-2' } }, kinds), /weicht inzwischen ab/);
});

test('list names claims that are not shown', () => {
  assert.match(claimRows([claim], 101), /100 weitere/);
  assert.match(claimRows([], 0), /Kein Schaden/);
});
