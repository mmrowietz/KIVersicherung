import test from 'node:test';
import assert from 'node:assert/strict';
import { databaseStepView } from '../webapp/process-view.mjs';

test('Schrittdetails zeigen Datenzugriffe und Planungsstand', () => {
  const view = databaseStepView({ state: 'planned', transaction: 'planned', scope: 'Bericht',
    accesses: [{ data: 'reports', operation: 'append' }], rules: ['Freigabe'], events: [] },
  [{ id: 'reports', description: 'Berichte', tables: [], history: 'planned' }]);
  assert.match(view, /Geplant/);
  assert.match(view, /Ergänzen/);
  assert.match(view, /Berichte/);
  assert.match(view, /Freigabe/);
});
