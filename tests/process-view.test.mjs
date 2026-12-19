import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute, processHref } from '../webapp/navigation.mjs';
import { processLayers } from '../webapp/process-view.mjs';

test('opens a process by its URL', () => {
  assert.deepEqual(parseRoute(processHref('policy-issuance')), { page: 'process', id: 'policy-issuance' });
});

test('groups parallel steps and orders prerequisites', () => {
  const steps = [
    { id: 'finish', depends_on: ['a', 'b'] },
    { id: 'a', depends_on: [] },
    { id: 'b', depends_on: [] },
  ];
  assert.deepEqual(processLayers(steps).map((layer) => layer.map((step) => step.id)), [['a', 'b'], ['finish']]);
});

test('rejects invalid dependency graphs', () => {
  assert.throws(() => processLayers([{ id: 'a', depends_on: ['a'] }]));
  assert.throws(() => processLayers([{ id: 'a', depends_on: ['missing'] }]));
  assert.throws(() => processLayers([{ id: 'a', depends_on: [] }, { id: 'a', depends_on: [] }]));
});
