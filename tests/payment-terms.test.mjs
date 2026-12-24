import test from 'node:test';
import assert from 'node:assert/strict';
import { frequencySelect, submitTerms, termsForms } from '../webapp/payment-terms.mjs';
import { accountText } from '../webapp/payments-view.mjs';

const options = [{ frequency: 'yearly', surcharge_percent: '0' }, { frequency: 'monthly', surcharge_percent: '3' }];
const mandate = { reference: 'KIV-1', account_holder: '<Ada>', iban: 'DE** **** 3000', effective_at: '2026-01-01' };

test('Zahlweise und Mandat werden mit passenden Formularen angezeigt', () => {
  const html = termsForms({ payment_terms: { frequency: 'yearly', next: { frequency: 'yearly', effective_at: '2027-01-01' }, options },
    mandate: { active: mandate, ended: [{ ...mandate, reference: 'KIV-0', ended_kind: 'replaced', ended_at: '2026-01-01' }] } });
  assert.match(html, /monatlich \(3 % Zuschlag\)/);
  assert.doesNotMatch(html, /<option value="yearly">|<Ada>/);
  assert.match(html, /KIV-0 .* ersetzt 2026-01-01/);
  assert.match(html, /data-terms="revoke"/);
});

test('Ohne Folgezeitraum und Mandat entfallen Änderung und Widerruf', () => {
  const html = termsForms({ payment_terms: { frequency: 'monthly', next: null, options }, mandate: { active: null, ended: [] } });
  assert.doesNotMatch(html, /data-terms="(frequency|revoke)"/);
  assert.match(html, /Mandat erteilen/);
});

test('Vorgänge gehen an die passende Route', () => {
  const calls = [], send = (...args) => calls.push(args);
  submitTerms(send, 'p', 'frequency', new Map([['frequency', 'monthly'], ['reason', '']]));
  submitTerms(send, 'p', 'mandate', new Map([['account_holder', 'A'], ['iban', 'X']]));
  submitTerms(send, 'p', 'revoke', new Map([['reason', 'r']]));
  assert.deepEqual(calls, [['/api/policies/p/payment-frequency', { frequency: 'monthly', reason: null }],
    ['/api/policies/p/mandate', { account_holder: 'A', iban: 'X' }], ['/api/policies/p/mandate/revoke', { reason: 'r' }]]);
  assert.match(frequencySelect(), /value="quarterly"/);
});

test('Der Zahlungsstand nennt jede Rate', () => {
  const part = (position, open, status) => ({ position, amount: '25.00', open, status, due_date: `2026-0${position}-01` });
  const text = accountText({ currency: 'EUR', billed: '50.00', paid: '25.00', balance: '25.00', overdue: '0.00', credit: '0.00', payments: [],
    invoices: [{ id: 'i', number: 'RE-1', kind: 'premium', amount: '50.00', open: '25.00', status: 'partial', currency: 'EUR', due_date: '2026-01-01',
      installments: [part(1, '0.00', 'settled'), part(2, '25.00', 'open')] }] });
  assert.match(text, /1\. Rate · 25\.00 EUR · fällig 2026-01-01 · ausgeglichen/);
  assert.match(text, /2\. Rate · 25\.00 EUR · fällig 2026-02-01 · offen/);
});
