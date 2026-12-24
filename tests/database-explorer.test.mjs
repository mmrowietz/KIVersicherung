import test from 'node:test';
import assert from 'node:assert/strict';
import { tableGroups } from '../webapp/database-explorer.mjs';
import { areaLinks, databaseMap, shortList, tableDiagram, tableLayers } from '../webapp/technical-workspace/database-map.mjs';

const table = (name, area, targets = [], count = 1, dataset = area) => ({ name, area, dataset, count, columns: [],
  references: targets.map((target) => ({ column: `${target}_id`, table: target, target: 'id' })) });
const area = (id, name) => ({ id, name, description: name, datasets: [{ id, description: `${name} im Bestand` }] });
const tables = [table('customers', 'customers', [], 4), table('policies', 'policies', ['customers']),
  table('versions', 'policies', ['policies', 'customers', 'customers'], 1200), table('notes', 'policies', ['versions', 'policies', 'notes'], 0)];
const database = { id: 'contracts', name: 'Verträge <x>', file: 'automation.db', available: true, tables,
  areas: [area('customers', 'Kunden'), area('policies', 'Verträge')] };

test('Verweise zwischen Bereichen sind je Paar zusammengefasst', () => {
  assert.deepEqual(areaLinks(tables), [{ pair: ['customers', 'policies'], count: 2 }]);
});

test('Karte zeigt Datenbanken, Bereiche und nicht einsehbare Dateien', () => {
  const html = databaseMap([database, { id: 'c', name: 'Beiträge', file: 'calculations.db', available: false }],
    [{ name: 'Konten', file: 'auth.db', reason: 'Nicht einsehbar.' }], { database: 'contracts', area: 'policies' });
  assert.match(html, /Verträge &lt;x&gt; · automation.db/);
  assert.match(html, /3 Tabellen · 1.201 Zeilen/);
  assert.match(html, /calculations.db[^]*Ist noch nicht vorhanden[^]*auth.db[^]*Nicht einsehbar/);
  assert.equal(html.match(/aria-pressed="true"/g).length, 1);
  assert.equal(html.match(/class="map-line active"/g).length, 1);
  assert.doesNotMatch(html, /undefined|NaN|<x>/);
});

test('Unbekannte Bereiche erhalten einen eigenen Platz', () => {
  const ids = ['customers', 'policies', 'claims', 'billing', 'dunning', 'neu1', 'neu2'];
  const html = databaseMap([{ ...database, areas: ids.map((id) => area(id, id)), tables: ids.map((id) => table(id, id)) }]);
  const places = [...html.matchAll(/class="diagram-node" x="([\d.]+)" y="([\d.]+)"/g)].map((m) => `${m[1]}/${m[2]}`);
  assert.equal(new Set(places).size, ids.length);
});

test('Tabellen stehen unter ihren Bezugstabellen, auch bei Kreisverweisen', () => {
  assert.deepEqual(tableLayers(tables).layers, [['customers'], ['policies'], ['versions'], ['notes']]);
  const circle = tableLayers([table('a', 'x', ['b']), table('b', 'x', ['a'])]).layers;
  assert.deepEqual(circle.flat().sort(), ['a', 'b']);
});

test('Tabellendiagramm nennt Verweise nach außen und bleibt vollständig', () => {
  const own = tables.filter((item) => item.area === 'policies');
  const html = tableDiagram(own, () => 'Kunden', 'policies');
  assert.equal(html.match(/data-table=/g).length, 3);
  assert.match(html, /→ Kunden/);
  assert.match(html, /map-node empty[^]*data-table="notes"/);
  assert.doesNotMatch(html, /undefined|NaN/);
  const many = Array.from({ length: 11 }, (_, i) => table(`t${i}`, 'x', i ? ['t0'] : []));
  assert.equal(tableDiagram(many, () => '').match(/data-table=/g).length, 11);
});

test('Lange Verweislisten werden gekürzt', () => {
  assert.equal(shortList(['Kunden', 'Verträge']), 'Kunden, Verträge');
  assert.equal(shortList(['Kunden', 'Rechnung und Zahlung', 'Schäden', 'Verträge']), 'Kunden, Rechnung und Zahlung +2');
});

test('Suche findet Namen und Inhalte und blendet leere Tabellen aus', () => {
  const [customers, policies] = database.areas;
  assert.match(tableGroups(database, policies, { query: 'NOTE' }), /notes/);
  assert.equal(tableGroups(database, policies, { query: 'note', filled: true }), '');
  assert.match(tableGroups(database, customers, { query: 'bestand' }), /customers/);
  assert.equal(tableGroups(database, customers, { query: 'xyz' }), '');
});
