import test from 'node:test';
import assert from 'node:assert/strict';
import { checkResult, createForm, decisionPanel, reportRequest, reportView, sectionTable, valueText, versionList } from '../webapp/internal-workspace/reports.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const row = (product, value, previous = 0) => ({ code: 'premium_open', section: 'premiums', label: 'Offene Beiträge', unit: 'amount', product, value, previous });
const report = {
  id: 3, quarter: '2026-Q4', label: '4. Quartal 2026', version: 2, known_at: '2027-01-01T05:00:00+00:00', recorded_by: 'system', ruleset: 'quartalsbericht-v1', content_sha256: 'ab12',
  state: 'draft', state_label: 'Entwurf', latest: true, outcome: null, sections: { premiums: 'Beiträge' }, meanings: { premium_open: 'Summe der offenen Konten.' }, totals: [row(null, 12345, -5)],
  content: { lines: { phv: 'Privathaftpflicht' }, figures: [row('phv', 12345, -5)], checks: [{ label: 'Konten', passed: true }, { label: 'Verträge', passed: false }],
    open_points: ['<Lücke>'], corrections: [], compared_with: null, limits: ['Rückversicherung fehlt.'] },
};
const plain = (html) => html.replace(/\u00a0/g, ' ');

test('Seite mit und ohne Bericht gehört nur zur internen Steuerung', () => {
  assert.deepEqual(areaLocation('/intern', '#/reports'), { area: 'internal', page: 'reports' });
  assert.deepEqual(areaLocation('/intern', '#/reports/3'), { area: 'internal', page: 'reports', id: '3' });
  assert.equal(areaLocation('/intern', '#/reports/x').page, 'not-found');
  assert.equal(areaLocation('/kundenportal', '#/reports').page, 'not-found');
});

test('Beträge kommen in Cent, Anzahlen unverändert', () => {
  assert.equal(plain(valueText(123456, 'amount')), '1.234,56 €');
  assert.equal(plain(valueText(-5, 'amount')), '-0,05 €');
  assert.equal(valueText(1234, 'count'), '1.234');
});

test('Zeilen je Sparte erscheinen erst bei mehreren Sparten', () => {
  assert.doesNotMatch(sectionTable(report, 'premiums'), /Sparte/);
  const two = { ...report, content: { ...report.content, lines: { phv: 'Privathaftpflicht', hr: '<Hausrat>', leer: 'Leer' }, figures: [row('phv', 12345), row('hr', 100), row('leer', 0)] } };
  assert.match(sectionTable(two, 'premiums'), /Gesamt[\s\S]*Privathaftpflicht[\s\S]*&lt;Hausrat&gt;/);
  assert.doesNotMatch(sectionTable(two, 'premiums'), /Leer/);
});

test('Freigeben kann nur die Geschäftsleitung und nur die neueste offene Fassung', () => {
  assert.match(decisionPanel(report, true), /data-report="approve"[\s\S]*data-report="return"/);
  assert.doesNotMatch(decisionPanel(report, false), /<form/);
  assert.doesNotMatch(decisionPanel({ ...report, latest: false }, true), /<form/);
  assert.match(decisionPanel({ ...report, outcome: 'returned', decided_at: '2027-01-02T10:00:00+00:00', decided_by: 'chefin', reason: '<Reserve>' }, true), /Zurückgegeben am 2027-01-02, 11:00 Uhr von chefin: &lt;Reserve&gt;/);
});

test('Bericht nennt Herkunft, offene Punkte, Prüfungen und Download', () => {
  const html = reportView(report, false);
  assert.match(html, /erstellt von Tageslauf · Regel quartalsbericht-v1/);
  assert.match(html, /&lt;Lücke&gt;/);
  assert.match(html, /Bestanden:<\/strong> Konten[\s\S]*Nicht bestanden:<\/strong> Verträge/);
  assert.match(html, /href="\/api\/internal\/reports\/3\/csv" download/);
  assert.match(html, /keinen Bericht zum Vergleichen/);
  const corrected = { ...report, content: { ...report.content, corrections: [{ label: 'Offene Beiträge', unit: 'amount', product: 'phv', reported: 0, now: 500 }] } };
  assert.match(plain(reportView(corrected, false)), /Damals berichtet[\s\S]*Privathaftpflicht[\s\S]*0,00 €[\s\S]*5,00 €/);
});

test('Nachrechnung unterscheidet Fehler und spätere Buchungen', () => {
  const change = { label: 'Offene Beiträge', unit: 'amount', product: 'phv', stored: 100, now: 200, previous_changed: true };
  assert.match(checkResult({ intact: true, reproduced: true, deviations: [], changes: [] }, {}), /dieselben Zahlen[\s\S]*ändert sich keine Zahl/);
  assert.match(checkResult({ intact: true, reproduced: true, deviations: [], changes: [change] }, report.content.lines), /Eine neue Fassung würde[\s\S]*Auch das Vorquartal/);
  assert.match(checkResult({ intact: true, reproduced: false, deviations: [change], changes: [] }, {}), /ergibt andere Zahlen/);
  assert.match(checkResult({ intact: false, reproduced: false, deviations: [], changes: [] }, {}), /Prüfsumme passt nicht/);
});

test('Liste, Formular und Anfragen', () => {
  assert.match(versionList([], null), /noch keinen Bericht/);
  assert.match(versionList([report], 3), /href="#\/reports\/3" aria-current="true"/);
  assert.equal(createForm([]), '');
  assert.match(createForm([{ code: '2026-Q4', label: '4. Quartal 2026' }]), /<option value="2026-Q4">4. Quartal 2026/);
  assert.deepEqual(reportRequest('create', null, new Map([['quarter', '2026-Q4']])), ['/api/internal/reports', { quarter: '2026-Q4' }]);
  assert.deepEqual(reportRequest('approve', '3', new Map()), ['/api/internal/reports/3/approve', {}]);
  assert.deepEqual(reportRequest('return', 3, new Map([['reason', ' Reserve ']])), ['/api/internal/reports/3/return', { reason: 'Reserve' }]);
});
