import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute } from '../webapp/navigation.mjs';
import { billingText, policySummary, termText } from '../webapp/policies-view.mjs';

test('Policenverwaltung hat eine eigene Route und zeigt den Vertragsstatus', () => {
  assert.deepEqual(parseRoute('#/policies'), { page: 'policies' });
  assert.equal(policySummary({ status: 'active', quote: { version: 'demo-2', premium: '50.00' } }),
    'Aktiv · demo-2 · 50.00 EUR / Jahr');
});

test('Rechnungen und Dokumente werden als Text zusammengefasst', () => {
  const text = billingText([{ number: 'RE-2026-000001', kind: 'premium', amount: '50.00', currency: 'EUR', due_date: '2027-01-01' }],
    [{ content: 'Versicherungsschein' }]);
  assert.match(text, /RE-2026-000001 · Rechnung · 50\.00 EUR/);
  assert.match(text, /Versicherungsschein/);
  assert.match(billingText([{ number: 'RE-2026-000002', kind: 'adjustment', amount: '3.00', currency: 'EUR', due_date: '2027-01-01' }], []),
    /RE-2026-000002 · Nachbelastung · 3\.00 EUR/);
  assert.match(billingText([], []), /keine Rechnungen/);
});

test('Vertragsende nennt die automatische Verlängerung', () => {
  assert.equal(termText({}), 'Offen');
  assert.equal(termText({ effective_until: '2027-01-01', renews: false }), '2027-01-01');
  assert.equal(termText({ effective_until: '2028-01-01', cancelled_to: '2027-01-01' }), '2027-01-01, gekündigt');
  assert.match(termText({ effective_until: '2027-01-01', renews: true }), /verlängert sich/);
});
