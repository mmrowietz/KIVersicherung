import test from 'node:test';
import assert from 'node:assert/strict';
import { contractConditions } from '../webapp/shared/conditions.mjs';
import { productCatalogView } from '../webapp/shared/product-catalog-view.mjs';

const conditions = { version: 'demo-4', effective_at: '2027-02-01', exclusions: ['<Vorsatz>'], general: ['Kündigung: 14 Tage'],
  coverages: [{ id: 'a', title: 'Schlüssel & Co', paragraphs: ['Wir ersetzen Schlösser.', 'Selbstbeteiligung je Schaden: 150 EUR.'] }] };

test('Bedingungen zum Vertrag nennen Tarif, Tag, Leistungen und Ausschlüsse', () => {
  const html = contractConditions(conditions);
  assert.match(html, /Tarif demo-4 am 2027-02-01[^]*<h4>Schlüssel &amp; Co<\/h4>[^]*Wir ersetzen Schlösser[^]*nicht versichert[^]*&lt;Vorsatz&gt;[^]*Kündigung/);
  assert.doesNotMatch(contractConditions({ ...conditions, exclusions: [] }), /nicht versichert/);
});

test('Die Produktseite zeigt Beträge lesbar und die Bedingungen zum Aufklappen', () => {
  const version = { version: 'demo-4', valid_from: '2026-01-01', new_business: true, conditions,
    contents: [{ title: 'Schlüssel', description: 'Verlust', limit: '20000000', deductible: '150' }, { title: 'Ohne', description: 'Grenze', limit: null }] };
  const html = productCatalogView([{ id: 'p', name: 'P', products: [{ id: 'phv-demo', name: 'PHV', versions: [version] }] }], ['p', 'phv-demo', 'demo-4']);
  assert.match(html, /Bis 20\.000\.000 EUR je Schaden · Selbstbeteiligung 150 EUR/);
  assert.match(html, /<h2>Bedingungen<\/h2><details><summary>[^]*Wir ersetzen Schlösser/);
});
