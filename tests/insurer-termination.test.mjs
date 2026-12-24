import test from 'node:test';
import assert from 'node:assert/strict';
import { insurerForms, proposalList, submitInsurer } from '../webapp/insurer-termination.mjs';

test('Kündigungsvorschläge zeigen Betrag und beide Entscheidungen', () => {
  assert.equal(proposalList([]), '');
  const html = proposalList([{ policy_id: 'p1', customer_name: '<Ada>', overdue: '50.00', currency: 'EUR', proposed_at: '2026-01-01', earliest: '2026-01-02' }]);
  assert.match(html, /&lt;Ada&gt; · Police p1/);
  assert.match(html, /Überfällig: 50\.00 EUR/);
  assert.match(html, /data-insurer-action="cancel"/);
  assert.match(html, /data-insurer-action="reject"/);
});

test('Nur zulässige Kündigungen erhalten ein Formular', () => {
  const html = insurerForms([
    { code: 'insurer_ordinary', label: 'Ordentlich', earliest: '2027-01-01', allowed: true },
    { code: 'payment_default', label: 'Zahlungsverzug', earliest: '2026-01-01', allowed: false, message: 'Mahnung fehlt.' }]);
  assert.match(html, /value="insurer_ordinary"/);
  assert.doesNotMatch(html, /value="payment_default"/);
  assert.match(html, /Zahlungsverzug:<\/strong> Mahnung fehlt\./);
});

test('Entscheidungen gehen an die passende Route', () => {
  const calls = [], send = (...args) => calls.push(args);
  submitInsurer(send, 'p', 'cancel', new Map([['reason', 'payment_default'], ['effective_at', 'd']]));
  submitInsurer(send, 'p', 'reject', new Map([['reason', 'r']]));
  assert.deepEqual(calls, [['/api/policies/p/insurer-cancellation', { reason: 'payment_default', effective_at: 'd' }],
    ['/api/policies/p/termination-proposal/reject', { reason: 'r' }]]);
});
