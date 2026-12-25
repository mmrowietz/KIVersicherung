import test from 'node:test';
import assert from 'node:assert/strict';
import { cureLines, accountText, amountInput, paymentForms, submitPayment } from '../webapp/payments-view.mjs';
import { billingText } from '../webapp/policies-view.mjs';

const account = {
  currency: 'EUR', billed: '50.00', paid: '20.00', balance: '30.00', overdue: '30.00', credit: '0.00',
  invoices: [{ id: 'i1', number: 'RE-1', kind: 'premium', amount: '50.00', open: '30.00', status: 'overdue', currency: 'EUR', due_date: '2026-01-01' }],
  payments: [{ id: 'p1', kind: 'receipt', amount: '20.00', open: '0.00', currency: 'EUR', effective_at: '2026-01-05', invoice_id: 'i1', reference: '<b>x</b>' }]
};

test('Zahlungsstand nennt offenen Betrag, Status und Buchungen', () => {
  const text = accountText(account);
  assert.match(text, /RE-1 · Rechnung · 50\.00 EUR · fällig 2026-01-01 · überfällig, offen 30\.00 EUR/);
  assert.match(text, /2026-01-05 · Zahlungseingang · 20\.00 EUR · für RE-1/);
  assert.match(text, /Offen: 30\.00 EUR/);
  assert.match(text, /Davon überfällig: 30\.00 EUR/);
  assert.match(accountText({ ...account, balance: '-5.00', credit: '5.00', overdue: '0.00' }), /Guthaben: 5\.00 EUR$/);
  assert.match(billingText(account.invoices, [{ content: 'Schein' }], account), /überfällig[\s\S]*Schein/);
});

test('Rechnungen nennen die enthaltene Steuer, frühere ohne Ausweis nicht', () => {
  const taxed = { ...account.invoices[0], tax_rate: '19', tax_amount: '7.98' };
  assert.match(accountText({ ...account, invoices: [taxed] }), /RE-1[^\n]*\n  enthält 7\.98 EUR Versicherungsteuer \(19 %\)/);
  assert.match(billingText([taxed], []), /enthält 7\.98 EUR/);
  assert.doesNotMatch(accountText(account) + billingText(account.invoices, []), /steuer|undefined/i);
});

test('Formulare bieten nur mögliche Buchungen an und maskieren Texte', () => {
  const html = paymentForms(account, '2026-02-01');
  assert.match(html, /data-payment="receipt"/);
  assert.match(html, /data-payment="reverse"/);
  assert.doesNotMatch(html, /data-payment="payout"|<b>/);
  assert.match(paymentForms({ ...account, credit: '5.00' }, '2026-02-01'), /data-payment="payout"/);
  assert.doesNotMatch(paymentForms({ ...account, payments: [{ ...account.payments[0], reversed: true }] }, '2026-02-01'), /data-payment="reverse"/);
});

test('Deutsche Beträge werden umgerechnet, mehrdeutige bleiben unverändert', () => {
  assert.equal(amountInput('1.234,50'), '1234.50');
  assert.equal(amountInput(' 50,5 '), '50.5');
  assert.equal(amountInput('50.00'), '50.00');
  assert.equal(amountInput('1.234'), '1.234');
  assert.equal(amountInput('1,234,5'), '1,234,5');
});

test('Buchungen gehen an die passende Route', async () => {
  const calls = [];
  const request = (path, body) => calls.push([path, body]);
  submitPayment(request, 'x', 'receipt', new Map([['amount', '5,00'], ['effective_at', 'd'], ['invoice_id', ''], ['reference', '']]));
  submitPayment(request, 'x', 'reverse', new Map([['payment_id', 'p1'], ['kind', 'chargeback'], ['effective_at', 'd'], ['reason', 'r']]));
  assert.deepEqual(calls, [
    ['/api/policies/x/payments', { amount: '5.00', effective_at: 'd', invoice_id: null, reference: null }],
    ['/api/policies/x/payments/p1/reverse', { kind: 'chargeback', effective_at: 'd', reason: 'r' }]
  ]);
});

test('Mahnungen und Mahnsperre werden angezeigt und an die passende Route gesendet', () => {
  const notice = (stage) => ({ stage, amount: '30.00', currency: 'EUR', deadline: '2026-02-01', effective_at: '2026-01-18' });
  const dunning = { cases: [{ status: 'completed', notices: [notice(1), notice(2)] }], hold: null };
  const text = accountText({ ...account, dunning });
  assert.match(text, /1\. Mahnung · 30\.00 EUR · zahlbar bis 2026-02-01\n/);
  assert.match(text, /2\. Mahnung .* letzte Frist abgelaufen/);
  assert.match(paymentForms({ ...account, dunning }, '2026-02-01'), /data-payment="hold"/);
  const held = { ...account, dunning: { cases: [], hold: { reason: 'Klärung', last_day: null } } };
  assert.match(accountText(held), /Mahnsperre ohne Enddatum · Klärung/);
  assert.match(paymentForms(held, '2026-02-01'), /data-payment="release"/);
  const calls = [];
  submitPayment((...args) => calls.push(args), 'x', 'hold', new Map([['last_day', ''], ['reason', 'r']]));
  submitPayment((...args) => calls.push(args), 'x', 'release', new Map([['reason', 'r']]));
  assert.deepEqual(calls, [['/api/policies/x/dunning-hold', { reason: 'r', last_day: null }], ['/api/policies/x/dunning-hold/release', { reason: 'r' }]]);
});

test('zeigt die Zahlung, die eine Kündigung unwirksam macht, je Stand', () => {
  const cure = { amount: '70.00', currency: 'EUR', paid: '10.00', deadline: '2027-03-01', status: 'open', reason: null };
  const text = (change) => cureLines({ ...cure, ...change }).join(' ');
  assert.deepEqual(cureLines(null), []);
  assert.match(text({}), /70\.00 EUR bis 2027-03-01 wird sie unwirksam\. Bisher gezahlt: 10\.00 EUR/);
  assert.match(text({ deadline: null }), /innerhalb eines Monats nach Zugang/);
  assert.match(text({ status: 'expired' }), /endete am 2027-03-01/);
  assert.match(text({ status: 'reinstated' }), /Der Vertrag besteht fort/);
  assert.match(text({ status: 'blocked', reason: 'Anderer Vertrag.' }), /wird geprüft\. Anderer Vertrag\./);
});
