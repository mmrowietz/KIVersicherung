import test from 'node:test';
import assert from 'node:assert/strict';
import { internalLinks } from '../webapp/internal-workspace/navigation.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { menuEntry, publicLinks } from '../webapp/public-site/navigation.mjs';

test('Bereiche haben eigene Einstiege und bestehende Links bleiben erreichbar', () => {
  assert.deepEqual(areaLocation('/'), { area: 'public', page: 'start' });
  assert.deepEqual(areaLocation('/', '#/nachweis'), { area: 'public', page: 'nachweis' });
  assert.equal(menuEntry('nachweis'), 'antrag');
  assert.ok(!publicLinks.some(([id]) => id === 'nachweis'), 'Die Bestätigung gehört zum Menüpunkt Antrag');
  assert.deepEqual(areaLocation('/', '#/widerruf'), { area: 'public', page: 'widerruf' });
  assert.deepEqual(areaLocation('/', '#/zugang'), { area: 'public', page: 'zugang' });
  assert.deepEqual(areaLocation('/kundenportal', '#/policies'), { area: 'customer', page: 'policies' });
  assert.deepEqual(areaLocation('/intern'), { area: 'internal', page: 'overview' });
  assert.deepEqual(areaLocation('/technik'), { area: 'technical', page: 'architecture' });
  assert.equal(areaLocation('/', '#/applications').redirect, '/intern#/applications');
  assert.equal(areaLocation('/', '#/database').redirect, '/technik#/database');
  assert.equal(areaLocation('/kundenportal', '#/database').page, 'not-found');
  assert.equal(areaLocation('/intern', '#/processes/policy-issuance').page, 'not-found');
});

test('Module gehören in die Technik und operative Einstiege bleiben intern', () => {
  assert.deepEqual(areaLocation('/technik', '#/modules'), { area: 'technical', page: 'modules' });
  assert.deepEqual(areaLocation('/technik', '#/module/customers'), { area: 'technical', page: 'module', id: 'customers' });
  assert.equal(areaLocation('/', '#/module/customers').redirect, '/technik#/module/customers');
  assert.equal(areaLocation('/intern', '#/module/customers').redirect, '/technik#/module/customers');
  assert.deepEqual(areaLocation('/intern', '#/work-customers'), { area: 'internal', page: 'work', id: 'customers' });
  assert.equal(areaLocation('/technik', '#/work-customers').page, 'not-found');
});

test('every link of the internal menu opens a page', () => {
  for (const [id] of internalLinks) assert.notEqual(areaLocation('/intern', `#/${id}`).page, 'not-found', id);
});
