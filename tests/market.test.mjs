import assert from 'node:assert/strict';
import test from 'node:test';
import { comparisonTable, marketBody, marketCell, sourceCard } from '../webapp/internal-workspace/market.mjs';

const states = { insured: 'Versichert', not_insured: 'Nicht versichert', unknown: 'Nicht bekannt' };
const value = { state: 'insured', limit: '20000', deductible: '150.50', note: '<b>eigene</b> Worte', url: 'https://markt.example/a', source: 'Beispiel', location: 'Zeile 3', read_on: '2026-12-26', edition: null };

test('fehlende Angabe ist nicht bekannt und nie nicht versichert', () => {
  assert.match(marketCell(undefined, states), /Nicht bekannt/);
  assert.doesNotMatch(marketCell(undefined, states), /Nicht versichert/);
});

test('jede Angabe nennt Quelle, Lesetag und Fundstelle', () => {
  const html = marketCell(value, states);
  for (const part of ['20.000 EUR', '150,5 EUR', 'https://markt.example/a', 'Beispiel', 'Zeile 3', '2026-12-26', '&lt;b&gt;']) assert.ok(html.includes(part), part);
});

test('eigener Tarif steht neben den Marktprodukten', () => {
  const html = comparisonTable({ states, topics: [{ key: 'abroad', label: 'Ausland' }], own: [{ version: 'demo-4', values: { abroad: { state: 'not_insured', limit: null, deductible: null, coverages: [] } } }],
    products: [{ provider: 'A&B', name: 'Basis', values: {} }] });
  assert.ok(html.indexOf('demo-4') < html.indexOf('A&amp;B'));
  assert.match(html, /Nicht versichert[\s\S]*Nicht bekannt/);
});

test('nur die Rolle legal sieht das Prüfformular', () => {
  const source = { id: 1, name: 'x', url: 'https://markt.example/', kind_label: 'Seite', review: null, blocked: false, fetches: 0 };
  const state = { options: { robots: {}, terms: {}, decisions: {} }, limits: { max_per_day: 50, min_interval: 10 } };
  assert.doesNotMatch(sourceCard(source, { ...state, can_review: false }), /<form/);
  assert.match(sourceCard(source, { ...state, can_review: true }), /sources\/1\/reviews/);
});

test('leere Felder entfallen, Nummern werden Zahlen', () => {
  assert.deepEqual(marketBody([['product', '3'], ['source_id', '7'], ['limit', '150,50'], ['note', ' ']]), { source_id: 7, limit: '150.50' });
});
