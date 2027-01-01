import assert from 'node:assert/strict';
import test from 'node:test';
import { governanceRequest, governanceView, resolutionCard } from '../webapp/internal-workspace/governance.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { hasRole } from '../webapp/shared/auth.mjs';

const kinds = [{ code: 'appointment', label: 'Schlüsselfunktion besetzen', provisions: '§ 23 VAG', staffing: true }, { code: 'guideline', label: 'Leitlinie', provisions: '§ 23 VAG', staffing: false }];
const functions = [{ code: 'risk', title: 'Risikocontrolling', task: 'Überwacht', provisions: '§ 26 VAG', authority: 'BaFin', notice: '§ 47 VAG', terms: [], problems: ['<Rolle>'], candidates: ['ida'] }];
const item = { id: 3, kind: 'guideline', kind_label: 'Leitlinie', provisions: '§ 23 VAG', title: '<Strategie>', content: 'Text', details: {}, state: 'open', state_label: 'Offen',
  recorded_at: '2027-01-01T10:00:00+00:00', recorded_by: 'ida', votes: [], notice: null };
const staffing = { ...item, id: 4, kind: 'appointment', details: { function: 'risk', person: 'lena', deputy: null, starts_on: '2027-01-01' } };
const data = { kinds, functions, can_decide: true, user: 'lena', elsewhere: [], resolutions: [item] };
const form = (values) => { const result = new FormData(); Object.entries(values).forEach(([name, value]) => result.append(name, value)); return result; };

test('the page escapes texts and names vacant functions and conflicts', () => {
  const html = governanceView(data);
  assert.match(html, /&lt;Strategie&gt;/);
  assert.match(html, /Nicht besetzt/);
  assert.match(html, /&lt;Rolle&gt;/);
  assert.doesNotMatch(html, /<Strategie>/);
});

test('only the management votes, once and never on itself', () => {
  assert.match(resolutionCard(item, data), /data-vote="3"/);
  assert.doesNotMatch(resolutionCard(item, { ...data, can_decide: false }), /data-vote/);
  assert.match(resolutionCard(staffing, data), /eigene Besetzung/);
  const voted = { ...item, votes: [{ outcome: 'approved', recorded_by: 'lena', recorded_at: item.recorded_at, reason: null }] };
  assert.match(resolutionCard(voted, data), /zweite Person/);
});

test('an adopted change asks for the notice until it is recorded', () => {
  const adopted = { ...staffing, state: 'adopted', state_label: 'Beschlossen' };
  assert.match(resolutionCard(adopted, data), /data-notice="4"/);
  assert.match(resolutionCard({ ...adopted, notice: { submitted_on: '2027-01-01', reference: 'VA-1' } }, data), /Zeichen VA-1/);
  assert.doesNotMatch(resolutionCard({ ...item, state: 'adopted' }, data), /data-notice/);
});

test('forms become requests', () => {
  assert.deepEqual(governanceRequest({ vote: '3' }, form({ reason: ' ' }), 'rejected'), ['/api/internal/governance/resolutions/3/vote', { outcome: 'rejected', reason: null }]);
  assert.deepEqual(governanceRequest({ appoint: 'risk' }, form({ person: 'ida', deputy: '', starts_on: '2027-01-01', content: 'Zeugnis' }))[1],
    { kind: 'appointment', function: 'risk', person: 'ida', deputy: null, starts_on: '2027-01-01', content: 'Zeugnis' });
});

test('the audit role opens the internal areas but not the customer portal', () => {
  const audit = { roles: ['audit'] };
  assert.deepEqual(['internal', 'technical', 'admin', 'customer'].map((area) => hasRole(audit, area)), [true, true, true, false]);
  assert.equal(areaLocation('/intern', '#/governance').page, 'governance');
});
