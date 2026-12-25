import test from 'node:test';
import assert from 'node:assert/strict';
import { deathBody, deathForms } from '../webapp/death-report.mjs';
import { accountText, paymentForms } from '../webapp/payments-view.mjs';
import { accountCard } from '../webapp/admin/accounts-view.mjs';

const contact = { first_name: '<b>Carla</b>', last_name: 'Kontakt', street: 'Briefweg', house_number: '9', postal_code: '50667', city: 'Ort' };
const report = { date_of_death: '2026-12-01', evidence: 'Urkunde', recorded_by: 'x', recorded_at: '2026-12-05T10:00:00+00:00', contact,
  contracts: [{ policy_id: 'p1', outcome: 'ended', effective_at: '2026-12-02' }], retraction: null };

test('Geltende Meldung bietet nur die Rücknahme an', () => {
  const html = deathForms({ reports: [report], running: [] }, [], '2026-12-24');
  assert.match(html, /data-death-retract/);
  assert.match(html, /Police p1: endet zum 2026-12-02/);
  assert.ok(!html.includes('<b>Carla') && !/data-death>/.test(html));
});

test('Nach der Rücknahme ist eine neue Meldung möglich, Fortführung nur bei laufendem Vertrag', () => {
  const done = { ...report, retraction: { recorded_at: '2026-12-06T10:00:00+00:00', reason: 'Irrtum' } };
  const html = deathForms({ reports: [done], running: ['p1'] }, [{ id: 'k', first_name: 'B', last_name: 'M', city: 'X' }], '2026-12-24');
  assert.match(html, /Zurückgenommen am 2026-12-06: Irrtum/);
  assert.match(html, /data-continuation hidden disabled/);
  assert.match(html, /max="2026-12-24"/);
  assert.doesNotMatch(deathForms({ reports: [], running: [] }, [], '2026-12-24'), /data-continuation/);
});

test('Angaben zu Ansprechpartner und Fortführung bleiben getrennt', () => {
  const base = [['date_of_death', '2026-12-01'], ['evidence', 'Anruf'], ['contact_first_name', 'Carla'], ['first_name', 'Berta'], ['family', 'Single'], ['children', '1']];
  const plain = deathBody(new Map(base));
  assert.equal(plain.contact.first_name, 'Carla');
  assert.ok(!('email' in plain.contact) && !('continuation' in plain));
  const { continuation } = deathBody(new Map([...base, ['continuation', 'p1']]));
  assert.deepEqual([continuation.policy_id, continuation.customer.first_name, continuation.children], ['p1', 'Berta', 1]);
});

test('Ruhende Mahnungen lassen sich nicht wie eine Mahnsperre aufheben', () => {
  const account = { customer_id: 'a', currency: 'EUR', credit: '0.00', balance: '1.00', overdue: '0', billed: '1', paid: '0', invoices: [], payments: [],
    dunning: { cases: [], hold: { kind: 'death', effective_at: '2026-12-05', reason: 'Todesfallmeldung', last_day: null } } };
  assert.match(accountText(account), /Mahnungen ruhen seit 2026-12-05/);
  assert.doesNotMatch(paymentForms(account, '2026-12-24'), /data-payment="(release|hold)"/);
  assert.match(accountCard({ username: 'x', roles: 'customer', portal_locked: true }, []), /Portalzugang gesperrt/);
});
