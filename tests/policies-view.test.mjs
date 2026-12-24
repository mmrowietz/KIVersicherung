import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute } from '../webapp/navigation.mjs';
import { policySummary } from '../webapp/policies-view.mjs';

test('Policenverwaltung hat eine eigene Route und zeigt den Vertragsstatus', () => {
  assert.deepEqual(parseRoute('#/policies'), { page: 'policies' });
  assert.equal(policySummary({ status: 'active', quote: { version: 'demo-2', premium: '50.00' } }),
    'Aktiv · demo-2 · 50.00 EUR / Jahr');
});
