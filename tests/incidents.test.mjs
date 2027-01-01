import assert from 'node:assert/strict';
import test from 'node:test';
import { history, incidentList, incidentRequest, incidentView, localNow } from '../webapp/internal-workspace/incidents.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const duty = { code: 'data_breach', label: 'Datenpanne melden', basis: 'Art. 33 DSGVO', due_at: '2027-01-04T07:00:00+00:00', overdue: true };
const item = { id: 1, number: 'VF-2027-0001', title: '<Ausfall>', description: 'Text', known_at: '2027-01-01T07:00:00+00:00', occurred_at: null, recorded_by: 'anna', state: 'assessed', state_label: 'In Arbeit',
  duties: [duty], officer: null, criteria: [{ code: 'costs', text: 'Kosten', provision: 'Art. 7' }], risks: { none: 'kein Risiko', high: 'hohes Risiko' }, waivers: [{ code: 'protected', text: 'Verschlüsselt', provision: 'Art. 34' }],
  assessments: [{ criteria: ['costs'], major: false, proposed: true, proposal: 'Grund', risk: 'high', reason: 'Konten', recorded_at: '2027-01-01T08:00:00+00:00', recorded_by: 'anna' }],
  measures: [], submissions: [], notices: [], reminders: [], reports: [{ code: 'data_breach', label: 'Datenpanne', authority: 'Datenschutzaufsicht', draft: '[bitte ergänzen]' }], can_notify: true, can_waive: true, closure: null, recipients: 0 };
const form = (entries) => { const result = new FormData(); entries.forEach(([name, value]) => result.append(name, value)); return result; };

test('the list shows overdue duties and escapes titles', () => {
  const html = incidentList({ open: [item], closed: [], recent: 1 });
  assert.match(html, /&lt;Ausfall&gt;/);
  assert.match(html, /04\.01\.2027|2027-01-04/);
  assert.match(html, /überfällig/);
  assert.match(html, /1 Vorfall in den letzten/);
});

test('an open incident offers reports and letters, closing only without duties', () => {
  const html = incidentView(item);
  for (const action of ['submissions', 'notices', 'waiver', 'assessments', 'measures']) assert.match(html, new RegExp(`data-action="${action}"`));
  assert.doesNotMatch(html, /data-action="closure"/);
  assert.match(html, /nicht besetzt/);
  assert.match(incidentView({ ...item, duties: [] }), /data-action="closure"/);
});

test('a closed incident has no forms', () => {
  const html = incidentView({ ...item, state: 'closed', closure: { cause: 'Fehler', recorded_at: item.known_at } });
  assert.doesNotMatch(html, /<form/);
  assert.match(html, /Abgeschlossen am .*Fehler/);
});

test('the history keeps the proposal next to the decision', () => {
  assert.match(history(item), /nicht schwerwiegend, hohes Risiko\. Konten Vorschlag der Regel: schwerwiegend/);
});

test('forms become requests in local time', () => {
  assert.deepEqual(incidentRequest({ action: 'notices' }, '1', form([['numbers', 'A1\n B2 '], ['what', 'x']]))[1].recipients, ['A1', 'B2']);
  assert.equal(incidentRequest({ action: 'notices' }, '1', form([['all', 'yes']]))[1].recipients, 'all');
  assert.deepEqual(incidentRequest({ action: 'assessments' }, '1', form([['criteria', 'costs'], ['major', 'no'], ['risk', 'none'], ['reason', 'x']])),
    ['/api/internal/incidents/1/assessments', { criteria: ['costs'], major: false, risk: 'none', reason: 'x' }]);
  assert.equal(localNow(new Date('2027-07-01T10:05:00Z')), '2027-07-01T12:05');
  assert.deepEqual(areaLocation('/intern', '#/incidents/7'), { area: 'internal', page: 'incidents', id: '7' });
});
