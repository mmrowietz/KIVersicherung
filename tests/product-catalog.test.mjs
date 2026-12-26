import test from 'node:test';
import assert from 'node:assert/strict';
import { productFragment, productPath, findProductLevel } from '../webapp/shared/product-navigation.mjs';
import { productCatalogView, escapeText } from '../webapp/shared/product-catalog-view.mjs';

const lines = [
  { id: 'privat', name: 'Privatkunden', products: [
    { id: 'phv-demo', name: 'Privathaftpflicht', versions: [
      { version: 'demo-2', valid_from: '2026-01-01', valid_until: null, new_business: true,
        contents: [{ title: 'Personenschäden', description: 'Gesetzliche Haftpflicht', limit: '10 Mio. €' }] },
      { version: 'demo-1', valid_from: '2025-01-01', valid_until: '2025-12-31', new_business: false, contents: [] },
    ] },
  ] },
];

test('parses catalog and application routes and rejects invalid segments', () => {
  assert.deepEqual(productFragment('produkte'), { page: 'product-catalog', selection: [] });
  assert.deepEqual(productFragment('produkte/privat/phv-demo'), { page: 'product-catalog', selection: ['privat', 'phv-demo'] });
  assert.deepEqual(productFragment('antrag/privat/phv-demo/demo-2'), { page: 'antrag', selection: ['privat', 'phv-demo', 'demo-2'] });
  assert.equal(productFragment('antrag/privat'), null, 'Antrag braucht genau Sparte, Produkt und Version');
  assert.equal(productFragment('produkte/privat/phv-demo/demo-2/extra'), null, 'zu viele Segmente');
  assert.equal(productFragment('produkte/..%2Fgeheim'), null, 'unerlaubte Zeichen');
  assert.equal(productFragment('overview'), null, 'fremde Route');
});

test('product paths encode ids and round-trip through the parser', () => {
  assert.equal(productPath(), '#/produkte');
  assert.equal(productPath(['privat', 'phv-demo'], true), '#/antrag/privat/phv-demo');
  assert.equal(productPath(['a b']), '#/produkte/a%20b');
  assert.equal(productFragment(productPath(['privat', 'phv-demo', 'demo-2'], true).slice(2)).selection.length, 3);
});

test('finds product levels and reports unknown ids', () => {
  const full = findProductLevel(lines, ['privat', 'phv-demo', 'demo-2']);
  assert.equal(full.found, true);
  assert.equal(full.version.version, 'demo-2');
  assert.equal(findProductLevel(lines, []).found, true);
  assert.equal(findProductLevel(lines, ['privat', 'unbekannt']).found, false);
  assert.equal(findProductLevel(lines, ['privat', 'phv-demo', 'demo-9']).found, false);
});

test('overview lists lines, products and versions as links', () => {
  assert.match(productCatalogView(lines), /href="#\/produkte\/privat"[^>]*>.*Privatkunden/s);
  assert.match(productCatalogView(lines, ['privat']), /href="#\/produkte\/privat\/phv-demo"/);
  assert.match(productCatalogView(lines, ['privat', 'phv-demo']), /href="#\/produkte\/privat\/phv-demo\/demo-2"/);
});

test('version view shows contents and offers the application only for public new business', () => {
  const selection = ['privat', 'phv-demo', 'demo-2'];
  const publicView = productCatalogView(lines, selection, false);
  assert.match(publicView, /Gesetzliche Haftpflicht<\/p><p class="scope-note">Bis 10 Mio\. € je Schaden/);
  assert.match(publicView, /href="#\/antrag\/privat\/phv-demo\/demo-2"/);
  assert.match(publicView, /Beitrag berechnen und Antrag stellen/);
  assert.doesNotMatch(publicView, /<form/, 'Tarifangaben stehen nur in der Antragsstrecke');

  const technicalView = productCatalogView(lines, selection, true);
  assert.doesNotMatch(technicalView, /Antrag stellen/);
  assert.match(technicalView, /id="product-details"/);

  const oldVersion = productCatalogView(lines, ['privat', 'phv-demo', 'demo-1'], false);
  assert.doesNotMatch(oldVersion, /Antrag stellen/, 'Altbestand bekommt keinen Antrag');
  assert.match(productCatalogView(lines, ['privat', 'phv-demo']), /demo-1<\/h2><p>Gültig ab 2025-01-01 · Altbestand/);
});

test('user supplied text is escaped in every view', () => {
  const hostile = [{ id: 'x', name: '<img src=x onerror=alert(1)>', products: [] }];
  const html = productCatalogView(hostile);
  assert.doesNotMatch(html, /<img/);
  assert.match(html, /&lt;img/);
  assert.equal(escapeText(`a&<>"'`), 'a&amp;&lt;&gt;&quot;&#39;');
});

test('unknown selection shows a not-found message', () => {
  assert.match(productCatalogView(lines, ['privat', 'fehlt']), /Produktansicht nicht gefunden/);
});

test('nennt die Gültigkeit von Angeboten der Version und schweigt ohne Regel', () => {
  const view = (days) => productCatalogView([{ ...lines[0], products: [{ ...lines[0].products[0], versions: [{ ...lines[0].products[0].versions[0], offer_valid_days: days }] }] }], ['privat', 'phv-demo', 'demo-2']);
  assert.match(view(14), /Ein Angebot gilt 14 Tage, längstens bis zum Versicherungsbeginn/);
  assert.match(view(1), /gilt 1 Tag,/);
  assert.doesNotMatch(view(null), /Ein Angebot gilt/);
});
