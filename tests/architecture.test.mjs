import test from 'node:test';
import assert from 'node:assert/strict';
import { entities, relationships } from '../webapp/architecture.mjs';
import { architectureView } from '../webapp/architecture-view.mjs';
import { parseRoute } from '../webapp/navigation.mjs';

test('architecture route and view are available', () => {
  assert.deepEqual(parseRoute('#/architecture'), { page: 'architecture' });
  assert.match(architectureView(), /Beziehungen der Datenobjekte/);
});

test('each relationship refers to existing entities', () => {
  const ids = new Set(entities.map((entity) => entity.id));
  assert.equal(ids.size, entities.length);
  for (const edge of relationships) {
    assert.ok(ids.has(edge.from));
    assert.ok(ids.has(edge.to));
    assert.ok(edge.path);
  }
  assert.ok(relationships.some((edge) => edge.from === 'offers' && edge.to === 'policies' && edge.optional));
});
