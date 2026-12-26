import test from 'node:test';
import assert from 'node:assert/strict';
import { bar, landscapeView } from '../webapp/internal-workspace/market-landscape.mjs';

const labels = { documents: 'Bedingungen', product: 'Produktseite', none: 'Keine Fundstelle' };
const benefit = { complete: 'Alle erfasst', partial: 'Teilweise', none: 'Nicht erfasst' };
const topics = [{ key: 'property', label: 'Sache' }, { key: 'injury', label: 'Person' }];
const view = {
  read_on: '2026-12-26', total: 2, declared: 1, benefit_labels: benefit, info: labels, topics,
  counts: { info: { documents: 1, product: 1, none: 0 }, benefits: { complete: 0, partial: 1, none: 1 }, stages: { suggestion: 1, recorded: 1, missing: 0 } },
  stage_labels: { suggestion: 'Vorschlag offen', recorded: 'Tarif erfasst', missing: 'Quelle fehlt' },
  participants: [
    { key: 'gdv:1', name: 'Alpha <b>AG', website: 'https://www.alpha.example', declared: true, info: 'documents', benefits: 'partial', stage: 'recorded',
      places: [{ title: 'Bedingungen', url: 'https://www.alpha.example/b', documents: 2, kind: 'documents' }],
      products: [{ id: 1, name: 'Basis', benefits: 'partial', recorded: 1, states: { property: 'insured' } }] },
    { key: 'eingetragen:Beta', name: 'Beta', website: null, declared: false, info: 'product', benefits: 'none', stage: 'suggestion',
      places: [{ title: 'Quelle', url: 'https://www.beta.example/q', documents: 0, kind: 'product' }], products: [] },
  ],
};

test('bar shows each part with its count and a legend, zero parts are left out', () => {
  const html = bar('Produktinformationen', ['documents', 'product', 'none'], { documents: 3, product: 0, none: 1 }, labels, 4);
  assert.match(html, /landscape-part--documents" style="flex:3 0 0"/);
  assert.doesNotMatch(html, /landscape-part landscape-part--product"/, 'Leere Strecke fehlt im Balken');
  assert.match(html, /Keine Fundstelle: <strong>1<\/strong>/);
  assert.match(html, /aria-label="Produktinformationen: Bedingungen 3, Produktseite 0, Keine Fundstelle 1"/);
});

test('landscape view escapes names and lists products with their state', () => {
  const html = landscapeView(view);
  assert.match(html, /Alpha &lt;b&gt;AG/);
  assert.doesNotMatch(html, /<b>AG/);
  assert.match(html, /Basis: Teilweise, 1 von 2 Themen erfasst/);
  assert.match(html, /Nicht im Verzeichnis, nur über den Tarif eingetragen/);
  assert.match(html, /rel="noopener noreferrer"/);
  assert.match(html, /Stand 26\.12\.2026/);
});

test('matrix names the state of every topic and marks missing data as not known', () => {
  const html = landscapeView(view);
  assert.match(html, /<th scope="row">Sache<\/th><td>Versichert<\/td>/);
  assert.match(html, /<th scope="row">Person<\/th><td>Keine Angabe<\/td>/);
});

test('every participant shows its stage, open steps lead to the place to act', () => {
  const html = landscapeView(view);
  assert.match(html, /data-stage="suggestion">[^]*?<a href="#\/market-products">Vorschlag offen<\/a>/);
  assert.match(html, /<option value="stage:recorded">/);
  assert.doesNotMatch(html, /Quelle fehlt/);
});

test('without a directory the page says so and keeps its shape', () => {
  const html = landscapeView({ ...view, read_on: null, total: 0, declared: 0, participants: [], counts: { info: { documents: 0, product: 0, none: 0 }, benefits: { complete: 0, partial: 0, none: 0 }, stages: { suggestion: 0, recorded: 0, missing: 0 } } });
  assert.match(html, /Noch kein Verzeichnis übernommen/);
  assert.match(html, /Noch kein Tarif erfasst/);
});
