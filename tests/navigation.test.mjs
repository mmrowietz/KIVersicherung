import test from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute, moduleHref, findModule, filterModules } from '../webapp/navigation.mjs';

const modules = [
  { id: 'customers', name: 'Kundenverwaltung', description: 'Kontakte pflegen', category: 'core', responsibilities: ['Adressen'], connectsTo: ['Angebote'] },
  { id: 'documents', name: 'Dokumente', description: 'Dateien verwalten', category: 'support', responsibilities: ['Vorlagen'], connectsTo: ['Kundenverwaltung'] },
];

test('recognizes overview, process and module routes', () => {
  assert.deepEqual(parseRoute(''), { page: 'overview' });
  assert.deepEqual(parseRoute('#/overview'), { page: 'overview' });
  assert.deepEqual(parseRoute('#/database'), { page: 'database' });
  assert.deepEqual(parseRoute('#/applications'), { page: 'applications' });
  assert.deepEqual(parseRoute('#/processes'), { page: 'processes' });
  assert.deepEqual(parseRoute(moduleHref('customers')), { page: 'module', id: 'customers' });
  assert.deepEqual(parseRoute('#/unknown'), { page: 'not-found' });
});

test('finds modules by id and handles unknown ids', () => {
  assert.equal(findModule(modules, 'customers'), modules[0]);
  assert.equal(findModule(modules, 'missing'), undefined);
});

test('combines category and case insensitive search', () => {
  assert.deepEqual(filterModules(modules, 'all', '  ADRESSEN '), [modules[0]]);
  assert.deepEqual(filterModules(modules, 'support', 'kundenverwaltung'), [modules[1]]);
  assert.deepEqual(filterModules(modules, 'core', 'Vorlagen'), []);
  assert.deepEqual(filterModules(modules, 'all', ''), modules);
});
