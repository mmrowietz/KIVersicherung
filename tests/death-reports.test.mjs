import assert from 'node:assert/strict';
import test from 'node:test';
import { reportCard } from '../webapp/internal-workspace/death-reports.mjs';

const person = { first_name: 'Erika', last_name: 'Muster', street: 'Testweg', house_number: '1', postal_code: '10115', city: 'Berlin' };
const report = { id: 'r1', last_name: 'Beispiel', contract_number: 'P1', recorded_at: '2027-01-01T10:00:00+00:00', birth_date: '1990-01-01',
  date_of_death: '2026-12-30', relation: 'Tochter', contact: person, customer: { ...person, customer_id: 'c1' }, protected: true, file: null, result: null };

test('the evidence text claims a certificate only when one was uploaded', () => {
  assert.doesNotMatch(reportCard(report), /Sterbeurkunde geprüft/);
  assert.match(reportCard({ ...report, file: { file_name: 'urkunde.pdf' } }), /value="Online-Meldung, Sterbeurkunde geprüft"/);
});
