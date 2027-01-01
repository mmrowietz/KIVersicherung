import assert from 'node:assert/strict';
import test from 'node:test';
import { backupPanel, itOperationsRequest, itOperationsView, planPanel, providerPanel, systemPanel } from '../webapp/internal-workspace/it-operations.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const backup = { id: 1, folder: '20270101T080000000000', bytes: 2_500_000, recorded_at: '2027-01-01T08:00:00+00:00', entries: [{ name: 'automation.db' }], test: { outcome: 'passed', recorded_at: '2027-01-01T08:01:00+00:00' } };
const provider = { code: 'eigen-1', title: '<Druckerei>', service: 'Briefe', kind: 'outsourcing', kind_label: 'Ausgliederung', important: true, person: 'anna', contract: 'V-1', exit_plan: 'Zweiter', reason: null, resolution_id: 3, notified_on: null, ends_on: null, notice_needed: true, ended: false };
const data = { backups: [backup], place: { code: 'same_disk', label: 'eigener Ordner' }, running: true, keep_days: 14, test_days: 7, problems: [{ title: '<Plan>', reason: 'Fehlt' }], changes: [{ id: 1, recorded_at: backup.recorded_at }],
  plan: { adopted: null, waiting: false, due: true, due_on: null, draft: 'Es leitet: [bitte ergänzen]', missing: '[bitte ergänzen]' },
  providers: [provider], unrated: [{ code: 'github', title: 'GitHub', service: 'Code', used: true }], kinds: [{ code: 'outsourcing', label: 'Ausgliederung', basis: '§ 32 VAG' }], people: ['anna', 'max'], resolutions: [{ id: 3, title: 'Druck' }],
  systems: { databases: [{ file: 'automation.db', purpose: 'Verträge', present: true, tables: 9 }], folders: [], inbound: [], outbound: [], dependencies: [{ name: 'fpdf2', requirement: '>=2', installed: null }], settings: [{ name: 'KIV_MODEL_KEY', set: true }] } };
const form = (entries) => { const result = new FormData(); entries.forEach(([name, value]) => result.append(name, value)); return result; };

test('the page escapes all texts and lists open points', () => {
  const html = itOperationsView(data);
  assert.match(html, /&lt;Plan&gt;/);
  assert.match(html, /&lt;Druckerei&gt;/);
  assert.doesNotMatch(html, /<Druckerei>/);
});

test('backups warn when they share the disk', () => {
  assert.match(backupPanel(data), /2,5 MB/);
  assert.match(backupPanel(data), /Bestanden am/);
  assert.match(backupPanel(data), /KIV_BACKUP_DIR/);
  assert.doesNotMatch(backupPanel({ ...data, place: { code: 'separate', label: 'anderer Datenträger' } }), /KIV_BACKUP_DIR/);
  assert.match(backupPanel({ ...data, backups: [] }), /noch keine Sicherung\. Der nächste/);
  assert.match(backupPanel({ ...data, backups: [], running: false }), /wartet auf die Freigabe/);
});

test('the plan form disappears while a version waits for votes', () => {
  assert.match(planPanel(data), /<details open>.*data-plan/s);
  assert.doesNotMatch(planPanel({ plan: { ...data.plan, waiting: true } }), /data-plan/);
  const adopted = { title: 'Plan 2027', content: 'Wortlaut', decided_at: backup.recorded_at };
  assert.match(planPanel({ plan: { ...data.plan, adopted, due: false, due_on: '2028-01-01' } }), /Plan 2027.*neu zu beschließen/s);
});

test('providers keep their values in the form', () => {
  const html = providerPanel(data);
  assert.match(html, /<option value="anna" selected>/);
  assert.match(html, /<option value="3" selected>Druck/);
  assert.match(html, /Im Einsatz, nicht eingestuft/);
  assert.match(html, /noch nicht angezeigt/);
});

test('the register names settings without values', () => {
  const html = systemPanel(data);
  assert.match(html, /KIV_MODEL_KEY<\/td><td>Ja/);
  assert.match(html, /Nicht installiert/);
});

test('forms become requests', () => {
  assert.deepEqual(itOperationsRequest({ plan: '' }, form([['title', 'Plan'], ['content', ' Text ']])), ['/api/internal/governance/resolutions', { kind: 'emergency', title: 'Plan', content: 'Text' }]);
  const [path, body] = itOperationsRequest({ provider: 'github' }, form([['kind', 'ict'], ['important', 'on'], ['person', 'anna'], ['resolution_id', '3'], ['reason', ' ']]));
  assert.equal(path, '/api/internal/it-operations/providers');
  assert.deepEqual([body.code, body.important, body.resolution_id, body.reason, 'title' in body], ['github', true, 3, null, false]);
  const fresh = itOperationsRequest({ provider: '' }, form([['title', 'Druckerei'], ['service', 'Briefe'], ['kind', 'none']]))[1];
  assert.deepEqual([fresh.title, fresh.important, fresh.resolution_id, 'code' in fresh], ['Druckerei', false, null, false]);
});

test('the page belongs to the internal area', () => assert.equal(areaLocation('/intern', '#/it-operations').page, 'it-operations'));
