import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { confirmForm, creditSection, declarationForm, portalSection, receipt, refundText, submitWithdrawal, withdrawalList } from '../webapp/shared/withdrawal.mjs';
import { accountText } from '../webapp/payments-view.mjs';

const values = { first_name: '<Ada>', last_name: 'Beispiel', contract_number: 'p-1', email: 'ada@example.invalid' };
const ordered = { amount: '50.00', currency: 'EUR', due_date: '2027-01-30', state: 'ordered', account: { iban: 'DE** **** 3000', account_holder: '<Ada>' }, finished_on: null };

test('Der Widerruf braucht Angaben und eine eigene Bestätigung', () => {
  const form = declarationForm(values);
  assert.equal((form.match(/ required/g) || []).length, 4);
  assert.doesNotMatch(form, /<Ada>|Widerruf bestätigen/);
  const confirm = confirmForm(values);
  assert.match(confirm, /Widerruf bestätigen/);
  assert.match(confirm, /&lt;Ada&gt;/);
});

test('Die Eingangsbestätigung ist speicherbar und Angaben sind berichtigbar', () => {
  const html = receipt({ reference: 'r-1', message: 'Eingegangen', confirmation: 'Eingang: 25.12.2026\n<x>' }, { values });
  assert.match(html, /download="widerruf-r-1\.txt"/);
  assert.match(html, /data-step="supplement"/);
  assert.doesNotMatch(html, /<x>|<Ada>|type="email"/);
});

test('Das Portal zeigt Frist, Entscheidung und Erstattung', () => {
  const view = { possible: true, deadline: '2027-01-15', withdrawn_at: null, covered_until: null, refund: null };
  assert.match(portalSection(view), /bis zum 2027-01-15 möglich[\s\S]*data-withdrawal="declare"/);
  assert.match(portalSection({ ...view, deadline: null }), /ohne Enddatum/);
  assert.doesNotMatch(portalSection({ ...view, possible: false }), /<form/);
  const missing = portalSection({ ...view, withdrawn_at: 'x', refund: { ...ordered, state: 'account_missing', account: null } });
  assert.match(missing, /fehlt ein Konto[\s\S]*data-withdrawal="account"/);
  assert.match(portalSection({ ...view, withdrawn_at: 'x', covered_until: '2027-01-02', refund: ordered }), /2027-01-02[\s\S]*&lt;Ada&gt;[\s\S]*Anderes Konto/);
  assert.doesNotMatch(portalSection({ ...view, withdrawn_at: 'x', refund: { ...ordered, state: 'paid' } }), /<form/);
});

test('Ein Guthaben außerhalb des Widerrufs führt zum selben Formular', () => {
  const account = { credit: '50.00', currency: 'EUR', refund: { ...ordered, state: 'account_missing', account: null } };
  assert.match(creditSection(account), /fehlt ein Konto[\s\S]*data-withdrawal="account"/);
  assert.match(creditSection({ ...account, refund: null }), /Guthaben beträgt 50\.00 EUR/);
  const done = creditSection({ credit: '0.00', currency: 'EUR', refund: { ...ordered, state: 'paid', finished_on: '2027-01-03' } });
  assert.match(done, /ausgezahlt[\s\S]*kein Guthaben/);
  assert.doesNotMatch(done, /<form/);
});

test('Jeder Stand der Erstattung hat einen Text, auch im Konto', () => {
  assert.equal(refundText(null), '');
  assert.match(refundText({ ...ordered, state: 'paid', finished_on: '2027-01-03' }), /am 2027-01-03 ausgezahlt/);
  assert.match(refundText({ ...ordered, state: 'settled' }), /kein Guthaben/);
  assert.match(refundText({ ...ordered, waits_until: '2027-01-08' }), /ab dem 2027-01-08, weil das Konto neu ist/);
  const account = { currency: 'EUR', billed: '0.00', paid: '0.00', balance: '0.00', overdue: '0.00', credit: '50.00', payments: [], invoices: [] };
  assert.match(accountText({ ...account, refund: ordered }), /Auszahlung: 50\.00 EUR bis zum 2027-01-30/);
});

test('Vorgänge gehen an die passende Route', () => {
  const calls = [], send = (...args) => calls.push(args);
  submitWithdrawal(send, 'p', 'declare', new Map());
  submitWithdrawal(send, 'p', 'account', new Map([['account_holder', 'A'], ['iban', 'X']]));
  assert.deepEqual(calls, [['/api/policies/p/withdrawal', {}], ['/api/policies/p/refund-account', { account_holder: 'A', iban: 'X' }]]);
});

test('Die interne Übersicht nennt Eingang und Ergebnis', () => {
  const item = { recorded_at: '2026-12-25T10:11:12+00:00', channel: 'public', ...values, outcome_label: 'Widerrufen', reason: '<b>', supplements: 1 };
  const html = withdrawalList({ total: 3, withdrawals: [item] });
  assert.match(html, /2026-12-25 10:11 UTC · Website/);
  assert.match(html, /neuesten 1/);
  assert.doesNotMatch(html, /<b>|<Ada>/);
  assert.match(withdrawalList({ total: 0, withdrawals: [] }), /Noch keine/);
});

test('Jede öffentliche Seite verlinkt den Widerruf', () => {
  assert.match(readFileSync(new URL('../webapp/public-site/navigation.mjs', import.meta.url), 'utf8'), /\['widerruf', 'Vertrag widerrufen'/);
  assert.match(readFileSync(new URL('../webapp/index.html', import.meta.url), 'utf8'), /<footer class="public-footer">[^]*href="\/#\/widerruf"[^>]*>Vertrag widerrufen</);
});
