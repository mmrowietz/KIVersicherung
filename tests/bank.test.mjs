import assert from 'node:assert/strict';
import test from 'node:test';
import { bankView, entryCard, hitCard, importMessage } from '../webapp/internal-workspace/bank.mjs';
import { accountText } from '../webapp/payments-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const entry = { id: 7, direction: 'credit', amount: '20.00', currency: 'EUR', booked_on: '2027-01-01', party_name: '<b>Ada</b>', iban: 'DE** 0001', purpose: 'Danke', reason_label: 'Unklar', conversation_id: null,
  candidates: [{ name: 'Ada Muster', basis: 'name' }], returnable: true };
const hit = { id: 3, name: 'Zarkon <i>', birth_date: null, purpose: 'payment', effective_at: '2027-01-01', reference: 'DEMO.1', programme: 'DEMO', rule: 'gleicher Name', outcome: null, outcome_label: 'offen', decisions: [], report: null,
  listed: { names: ['Zarkon'], birth_dates: ['1961-04-12'], countries: ['ZZ'] } };
const empty = { account: 'DE** 5100', standing: 'running', waiting: [], recent: [], orders: [], deviations: [], statements: [], reconciled: null, can_decide: false, sanctions: { list: null, hits: [], authority: 'Bundesbank' } };

test('Die Seite gehört nur zur internen Steuerung', () => {
  assert.equal(areaLocation('/intern', '#/bank').page, 'bank');
  assert.equal(areaLocation('/kundenportal', '#/bank').page, 'not-found');
});

test('Ohne Auszug nennt die Seite den nächsten Schritt', () => {
  const html = bankView(empty);
  for (const text of ['type="file"', 'Alle Umsätze sind zugeordnet', 'Keine Abweichung', 'Noch kein Auszug eingelesen']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /arbeitet gerade nicht/);
  assert.match(bankView({ ...empty, standing: 'paused' }), /arbeitet gerade nicht/);
});

test('Ein unklarer Eingang lässt sich zuordnen, zurückschicken oder begründen', () => {
  const html = entryCard(entry);
  assert.match(html, /bank\/entries\/7\/assignment[\s\S]*bank\/entries\/7\/return[\s\S]*bank\/entries\/7\/explanation/);
  assert.match(html, /Ada Muster · gleicher Name/);
  assert.doesNotMatch(html, /<b>/);
  const debit = entryCard({ ...entry, direction: 'debit', returnable: false, candidates: [] });
  assert.match(debit, /Abbuchung[\s\S]*Rücklastschrift buchen/);
  assert.doesNotMatch(debit, /zurücküberweisen/);
});

test('Nur die Rolle legal sieht die Entscheidung über einen Treffer', () => {
  assert.doesNotMatch(hitCard(hit, false, 'Bundesbank'), /<form|<i>/);
  assert.match(hitCard(hit, true, 'Bundesbank'), /value="excluded"[\s\S]*value="confirmed"/);
  const confirmed = hitCard({ ...hit, outcome: 'confirmed', outcome_label: 'bestätigt' }, true, 'Bundesbank');
  assert.match(confirmed, /hits\/3\/report/);
  assert.doesNotMatch(confirmed, /value="confirmed"/);
  assert.doesNotMatch(hitCard({ ...hit, outcome: 'confirmed', report: { submitted_on: '2027-01-01', authority: 'Bundesbank', recorded_by: 'legal' } }, true, 'x'), /<form/);
});

test('Ein bestätigter Treffer bleibt bis zur Meldung offen', () => {
  const view = (more) => bankView({ ...empty, sanctions: { ...empty.sanctions, hits: [{ ...hit, ...more }] } });
  assert.match(view({ outcome: 'confirmed' }), /Sanktionstreffer \(1\)/);
  assert.match(view({ outcome: 'excluded' }), /Sanktionstreffer \(0\)[\s\S]*Geklärt \(1\)/);
});

test('Die Meldung nach dem Einlesen nennt das Ergebnis', () => {
  const result = { reference: 'A-1', entries: 3, new: 2, assigned: 1, unclear: 1, failed: 0, known_file: false };
  assert.match(importMessage(result), /2 von 3 Umsätzen sind neu, 1 zugeordnet, 1 unklar\.$/);
  assert.match(importMessage({ ...result, failed: 1 }), /nächste Tageslauf/);
  assert.match(importMessage({ ...result, known_file: true }), /nichts gebucht/);
});

test('Das Konto nennt den Grund der Mahnpause', () => {
  const account = { currency: 'EUR', billed: '0.00', paid: '0.00', balance: '0.00', overdue: '0.00', credit: '0.00', payments: [], invoices: [],
    dunning: { cases: [], hold: { kind: 'bank', effective_at: '2027-01-01', last_day: null, reason: 'Ein Zahlungseingang wird geklärt' } } };
  assert.match(accountText(account), /ruhen seit 2027-01-01 · Ein Zahlungseingang/);
});
