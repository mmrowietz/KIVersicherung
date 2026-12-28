import test from 'node:test';
import assert from 'node:assert/strict';
import { insurerForms, proposalList, submitInsurer } from '../webapp/insurer-termination.mjs';

test('Kündigungsvorschläge zeigen Betrag und beide Entscheidungen', () => {
  assert.equal(proposalList([]), '');
  const html = proposalList([{ policy_id: 'p1', customer_name: '<Ada>', overdue: '50.00', currency: 'EUR', proposed_at: '2026-01-01', earliest: '2026-01-02',
    code: 'payment_default', label: 'Zahlungsverzug', retroactive: false }]);
  assert.match(html, /value="payment_default"/);
  assert.match(html, /Vertrag kündigen/);
  assert.match(html, /&lt;Ada&gt; · Police p1/);
  assert.match(html, /Überfällig: 50\.00 EUR/);
  assert.match(html, /data-insurer-action="cancel"/);
  assert.match(html, /data-insurer-action="reject"/);
});

test('Ein Grund gegen die Verlängerung nennt die Frist zum Entscheiden', () => {
  const html = proposalList([{ policy_id: 'p1', customer_name: 'Ada', cause: 'renewal', finding: '<Alter>', decide_until: '2026-09-25', overdue: '0.00', currency: 'EUR',
    proposed_at: '2026-08-20', earliest: '2026-12-31', code: 'insurer_ordinary', label: 'Ordentliche Kündigung', retroactive: false }]);
  assert.match(html, /&lt;Alter&gt; Entscheiden Sie bis 2026-09-25, sonst verlängert sich der Vertrag/);
  assert.doesNotMatch(html, /Überfällig/);
});

test('Nur zulässige Kündigungen erhalten ein Formular', () => {
  const html = insurerForms([
    { code: 'insurer_ordinary', label: 'Ordentlich', earliest: '2027-01-01', allowed: true },
    { code: 'payment_default', label: 'Zahlungsverzug', earliest: '2026-01-01', allowed: false, message: 'Mahnung fehlt.' }]);
  assert.match(html, /value="insurer_ordinary"/);
  assert.doesNotMatch(html, /value="payment_default"/);
  assert.match(html, /Zahlungsverzug:<\/strong> Mahnung fehlt\./);
});

test('Ein Rücktritt wirkt ab Beginn und lässt keinen Tag wählen', () => {
  const event = { code: 'first_premium_rescission', label: 'Rücktritt', earliest: '2026-01-01', allowed: true, retroactive: true };
  for (const html of [insurerForms([event]), proposalList([{ ...event, policy_id: 'p1', customer_name: 'Ada', overdue: '50.00', currency: 'EUR', proposed_at: '2026-02-10' }])]) {
    assert.match(html, /Vom Vertrag zurücktreten/);
    assert.match(html, /type="hidden" name="effective_at" value="2026-01-01"/);
    assert.doesNotMatch(html, /type="date"|Vertrag kündigen/);
  }
});

test('Entscheidungen gehen an die passende Route', () => {
  const calls = [], send = (...args) => calls.push(args);
  const chosen = [['preparation', 'f1'], ['reason.contract', 'default-unpaid@1']], justification = { code: 'default-unpaid', version: 1, fields: {} };
  submitInsurer(send, 'p', 'cancel', new Map([['reason', 'payment_default'], ['effective_at', 'd'], ...chosen]));
  submitInsurer(send, 'p', 'reject', new Map(chosen));
  assert.deepEqual(calls, [['/api/policies/p/insurer-cancellation', { reason: 'payment_default', effective_at: 'd', justification, preparation: 'f1' }],
    ['/api/policies/p/termination-proposal/reject', { reason: justification, preparation: 'f1' }]]);
});
