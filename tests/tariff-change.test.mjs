import test from 'node:test';
import assert from 'node:assert/strict';
import { compareForm, comparison, loadComparison, submitTariff } from '../webapp/tariff-change.mjs';

const tariff = { effective_at: '2027-01-01', version: 'demo-2', premium: '50.38', currency: 'EUR', requests: [], options: [
  { version: 'demo-3', outcome: 'accepted', premium: '66.52', decision_reason: 'ok', differences: ['Neu: <Schlüssel>, bis 50000 EUR'] }] };

test('Vergleich zeigt beide Beiträge und Leistungsunterschiede vor der Bestätigung', () => {
  const html = comparison(tariff);
  assert.match(html, /66\.52 EUR statt bisher 50\.38 EUR/);
  assert.match(html, /Neu: &lt;Schlüssel&gt;, bis 50000 EUR/);
  assert.match(html, /Wechsel verbindlich erfassen/);
  assert.match(html, /name="expected_premium" value="66\.52"/);
  assert.match(compareForm('2027-01-01'), /min="2027-01-01"/);
});

test('Nicht mögliche Wechsel nennen den Grund', () => {
  const option = { version: 'demo-3', premium: null, decision_reason: 'Höchstalter erreicht.', differences: [] };
  const rejected = comparison({ ...tariff, options: [{ ...option, outcome: 'rejected' }],
    requests: [{ outcome: 'rejected', effective_at: '2027-01-01', tariff_version: 'demo-3', decision_reason: 'Zu alt.' }] });
  assert.match(rejected, /nicht möglich: Höchstalter erreicht\./);
  assert.match(rejected, /Ablehnung festhalten/);
  assert.match(rejected, /2027-01-01 · demo-3 · Zu alt\./);
  const unavailable = comparison({ ...tariff, options: [{ ...option, outcome: 'unavailable' }] });
  assert.doesNotMatch(unavailable, /<form|Leistungen sind gleich/);
  assert.match(comparison({ ...tariff, options: [] }), /kein Wechsel vorgesehen/);
});

test('Vergleich und Bestätigung nutzen dieselbe Route', async () => {
  const calls = [];
  await loadComparison(async (path) => { calls.push(path); return { tariff }; }, 'p', '2027-01-01');
  submitTariff((...args) => calls.push(args), 'p', new Map([['version', 'demo-3'], ['effective_at', '2027-01-01'],
    ['expected_premium', '66.52'], ['reason', '']]));
  assert.deepEqual(calls, ['/api/policies/p/tariff?effective_at=2027-01-01',
    ['/api/policies/p/tariff', { version: 'demo-3', effective_at: '2027-01-01', expected_premium: '66.52', reason: null }]]);
});
