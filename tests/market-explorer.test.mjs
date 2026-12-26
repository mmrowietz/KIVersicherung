import assert from 'node:assert/strict';
import test from 'node:test';
import { explorerView, insurerList, pageCard, productList, productView, providerList, query, registerForm, suggestionView } from '../webapp/internal-workspace/market-explorer.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const states = { insured: 'Versichert', not_insured: 'Nicht versichert', unknown: 'Nicht bekannt' };
const info = { states, topics: [{ key: 'abroad', label: 'Ausland' }], sources: [{ id: 3, name: 'Register', kind: 'register', url: 'https://register.example/' }, { id: 4, name: 'Seite', kind: 'product_page', url: 'https://markt.example/a' }],
  options: { lines: { privathaftpflicht: 'Privathaftpflicht', hausrat: 'Hausrat' }, access: { domestic: 'Sitz in Deutschland' }, found: { documents: 'Mit Dokumentseite', none: 'Ohne Fundstelle' }, page_kinds: { ipid: 'Informationsblatt' } } };
const product = { id: 7, provider: 'A&B', name: 'Basis', line_label: 'Hausrat', compared: false, values: [], history: [], pages: [] };
const page = { id: 9, url: 'https://markt.example/a', kind_label: 'Seite', state: 'to_check', snapshot_id: 5, last_fetch: { started_at: '2026-12-26T10:00:00+00:00', outcome: 'new' }, fetchable: true };

test('Adresse eines Tarifs führt zur Einzelansicht', () => {
  assert.deepEqual(areaLocation('/intern', '#/market-products/12'), { area: 'internal', page: 'market-products', id: '12' });
  assert.equal(areaLocation('/intern', '#/market-products/x').page, 'not-found');
});

test('leere Filter entfallen', () => assert.equal(query({ q: 'a b', line: '', page: '2' }), 'q=a+b&page=2'));

test('fremde Texte werden maskiert, Verweise öffnen ohne Rückverweis', () => {
  const html = insurerList({ total: 1, page: 1, pages: 1, import: null, insurers: [{ entry: 'DE:"1:domestic', name: '<b>A</b>', commercial_name: null, access_label: 'Sitz', home_country: 'DE', website: 'https://a.example', products: 0 }] });
  assert.doesNotMatch(html, /<b>A/);
  assert.match(html, /data-insurer="DE:&quot;1:domestic"/);
  assert.match(html, /rel="noopener noreferrer">a\.example/);
  assert.match(productList({ total: 1, page: 1, pages: 2, products: [{ id: 7, provider: 'A&B', name: 'x', line_label: 'Hausrat', insured: 2, to_check: true }] }), /market-products\/7">A&amp;B[\s\S]*bitte prüfen/);
});

test('Abruf nur bei freigegebener Quelle, Bestätigung nur bei neuem Inhalt', () => {
  assert.match(pageCard(page), /pages\/9\/fetches[\s\S]*pages\/9\/checks/);
  const closed = pageCard({ ...page, fetchable: false, state: 'checked' });
  assert.doesNotMatch(closed, /<form/);
  assert.match(registerForm({ source: 'x', fetchable: true }), /register\/fetches/);
  assert.doesNotMatch(registerForm({ source: 'x', fetchable: false }), /<form/);
});

test('Anbieter zeigen Fundstellen oder den Weg über die Websuche', () => {
  const item = { name: 'A&B', website: 'https://www.a.example/', site: 'www.a.example', lines: ['Hausrat'], places: [] };
  const state = { read_on: '2026-12-26', counts: { documents: 1, none: 1 }, total: 2, page: 1, pages: 1, providers: [item, { ...item, places: [
    { url: 'https://www.a.example/avb', kind: 'documents', label: 'Downloads', documents: 3, opened: true }, { url: 'https://www.a.example/hausrat', kind: 'product', label: 'Hausrat', documents: 0, opened: false }] }] };
  const html = providerList(state, info.options.found);
  assert.match(html, /site%3Aa\.example%20Versicherungsbedingungen/);
  assert.match(html, /Downloads<\/a>, 3 Dokumente<\/li>[\s\S]*Hausrat<\/a> \(aus Websuche, nicht geöffnet\)/);
  assert.doesNotMatch(html, /A&B|undefined|NaN/);
  assert.match(providerList({ read_on: null }, {}), /mitgelieferten Angaben/);
});

test('Vorschläge füllen nur das Formular', () => {
  const found = { readable: true, url: page.url, passages: { abroad: [{ text: 'Weltweit <1 Jahr>', amounts: ['5000000'] }] }, documents: [{ url: 'https://markt.example/b.pdf', label: 'IPID', kind: 'ipid' }] };
  const html = suggestionView(found, { ...product, compared: true }, info.topics);
  assert.match(html, /&lt;1 Jahr&gt;[\s\S]*data-amount="5000000"[\s\S]*5\.000\.000 EUR/);
  assert.doesNotMatch(html, /<form/);
  assert.doesNotMatch(suggestionView(found, product, info.topics), /Weltweit/);
  assert.match(suggestionView({ readable: false }, product, []), /nicht als Text/);
});

test('andere Sparten erhalten freie Leistungen, das Verzeichnis ist keine Quelle dafür', () => {
  const html = productView(product, info);
  assert.match(html, /Leistung in eigenen Worten/);
  assert.doesNotMatch(html, /register\.example/);
  const compared = productView({ ...product, compared: true }, info);
  assert.match(compared, /Ausland[\s\S]*Nicht bekannt/);
  for (const view of [html, compared, explorerView(info)]) assert.doesNotMatch(view, /undefined|NaN/);
});
