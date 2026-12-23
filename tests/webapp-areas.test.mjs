import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';

test('Bereiche haben eigene Einstiege und bestehende Links bleiben erreichbar', () => {
  assert.deepEqual(areaLocation('/'), { area: 'public', page: 'start' });
  assert.deepEqual(areaLocation('/kundenportal', '#/policies'), { area: 'customer', page: 'policies' });
  assert.deepEqual(areaLocation('/intern'), { area: 'internal', page: 'overview' });
  assert.deepEqual(areaLocation('/technik'), { area: 'technical', page: 'architecture' });
  assert.equal(areaLocation('/', '#/applications').redirect, '/intern#/applications');
  assert.equal(areaLocation('/', '#/database').redirect, '/technik#/database');
  assert.equal(areaLocation('/kundenportal', '#/database').page, 'not-found');
  assert.equal(areaLocation('/intern', '#/processes/policy-issuance').page, 'not-found');
});
