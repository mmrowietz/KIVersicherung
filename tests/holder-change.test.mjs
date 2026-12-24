import test from 'node:test';
import assert from 'node:assert/strict';
import { holderForms, submitHolder } from '../webapp/holder-change.mjs';
import { paymentForms, submitPayment } from '../webapp/payments-view.mjs';
import { policySummary } from '../webapp/policies-view.mjs';

const holders = [{ customer_id: 'a', name: 'Ada <A>', from: '2026-01-01', to: '2026-06-01' },
  { customer_id: 'b', name: 'Berta', from: '2026-06-01', to: null }];

test('Zeitverlauf, Ablehnungen und auswählbare Kunden werden gezeigt', () => {
  const html = holderForms({ holders, requests: [{ outcome: 'accepted', decision_reason: 'ja' },
    { outcome: 'rejected', effective_at: '2026-05-01', decision_reason: 'Höchstalter' }] },
  [{ id: 'a', first_name: 'Ada', last_name: 'A', city: 'X' }, { id: 'b', first_name: 'Berta', last_name: 'B', city: 'X' }]);
  assert.match(html, /Ada &lt;A&gt; · ab 2026-01-01 bis 2026-06-01/);
  assert.match(html, /2026-05-01 · Höchstalter/);
  assert.match(html, /<option value="a">/);
  assert.doesNotMatch(html, /<option value="b">|· ja/);
});

test('Bestehender Kunde und neue Person werden getrennt gesendet', () => {
  const calls = [], send = (...args) => calls.push(args);
  const base = [['effective_at', '2027-01-01'], ['family', 'Single'], ['children', '2'], ['reason', 'r'], ['birth_date', '']];
  submitHolder(send, 'p', new Map([...base, ['customer_id', 'a'], ['first_name', 'unbenutzt']]));
  submitHolder(send, 'p', new Map([...base, ['customer_id', ''], ['first_name', 'Neu'], ['create_new', 'on']]));
  assert.equal(calls[0][0], '/api/policies/p/holder');
  assert.deepEqual(calls[0][1], { effective_at: '2027-01-01', family: 'Single', children: 2, reason: 'r', birth_date: null, customer_id: 'a' });
  assert.equal(calls[1][1].customer.first_name, 'Neu');
  assert.equal(calls[1][1].create_new, true);
  assert.equal('customer_id' in calls[1][1], false);
});

test('Buchungen gehen an das ausgewählte Konto', () => {
  const account = { customer_id: 'a', currency: 'EUR', credit: '0.00', invoices: [], payments: [],
    parties: [{ customer_id: 'b', name: 'Berta' }, { customer_id: 'a', name: 'Ada' }] };
  assert.match(paymentForms(account, '2026-01-01'), /data-party[\s\S]*<option value="a" selected>Ada/);
  assert.doesNotMatch(paymentForms({ ...account, parties: account.parties.slice(1) }, '2026-01-01'), /data-party/);
  const calls = [];
  submitPayment((...args) => calls.push(args), 'p', 'receipt', new Map([['amount', '5']]), 'a');
  assert.equal(calls[0][1].customer_id, 'a');
  assert.match(policySummary({ status: 'transferred' }), /Übertragen/);
});
