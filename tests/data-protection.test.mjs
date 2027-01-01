import test from 'node:test';
import assert from 'node:assert/strict';
import { assessmentPanel, dataProtectionRequest, documentCard, registerPanel } from '../webapp/internal-workspace/data-protection.mjs';

const register = { controller: 'KIV.', officer: null, measures: ['Rollen'], activities: [{ title: 'Kunden', purpose: '<b>', basis: 'Art. 6', persons: ['Kunden'], data: ['Stammdaten'], recipients: 'Keine', retention: '10 Jahre', provision: '§ 257 HGB', automatic: false }] };

test('Verzeichnis und Löschplan werden maskiert gezeigt', () => {
  const html = registerPanel({ register, register_current: false });
  assert.match(html, /&lt;b&gt;/);
  assert.match(html, /Noch von Hand/);
  assert.match(html, /nicht bestellt/);
});

test('ein neuer Bestand zeigt die Sperre, und nur die bestellte Person berät', () => {
  assert.match(assessmentPanel({ draft: 'x', required: true, documents: [] }), /erst danach/);
  const item = { id: 2, subject: 'assessment', content: 'x', sha256: 'a'.repeat(64), recorded_at: '2027-01-01T00:00:00+00:00', recorded_by: 'max', advice: null, resolution: null, confirmed: false };
  const subjects = { assessment: 'Folgenabschätzung' };
  assert.match(documentCard(item, { can_advise: true, subjects }), /data-advice="2"/);
  assert.doesNotMatch(documentCard(item, { can_advise: false, subjects }), /data-advice/);
});

test('die Aktionen gehen an die passenden Pfade', () => {
  assert.deepEqual(dataProtectionRequest({ save: 'register' }), ['/api/internal/data-protection/documents', { subject: 'register' }]);
  assert.deepEqual(dataProtectionRequest({ submit: '3' }), ['/api/internal/data-protection/documents/3/submit', {}]);
});
