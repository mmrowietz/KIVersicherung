import assert from 'node:assert/strict';
import test from 'node:test';
import { marketView, sourceGroups } from '../webapp/internal-workspace/market.mjs';
import { confirmBody, confirmForm, linkPanel, providerField, suggestionList } from '../webapp/internal-workspace/market-suggestions.mjs';

const states = { insured: 'Versichert', not_insured: 'Nicht versichert', unknown: 'Nicht bekannt' };
const topics = [{ key: 'abroad', label: 'Ausland' }, { key: 'favour', label: 'Gefälligkeit' }, { key: 'injury', label: 'Personen' }];
const companies = [{ entry: 'a', name: 'A&B', declares: true }, { entry: 'b', name: 'B', declares: false }];
const item = { id: 3, name: '<i>Basis', url: 'https://markt.example/a', basis: 'Vergleichstabelle', excerpt: 'Basis | <b>', known: 2, topics: 11, rules: 'tariferkennung-v1', fetched_at: '2026-12-26T10:00:00+00:00', gone: false, candidates: companies };
const suggested = { url: 'https://markt.example/a', source_id: 4, snapshot_id: 8, read_on: '2026-12-26', fetched_at: '2026-12-26T10:00:00+00:00', rules: 'tariferkennung-v1', gone: false,
  values: { abroad: { state: 'insured', limit: '1500.50', location: 'Zeile „Ausland“', text: 'bis 1.500,50 €' }, favour: { state: 'unknown', limit: null, location: 'Zeile', text: '' } } };
const product = { id: 7, values: [], suggested, provider_link: null, candidates: companies };

test('Vorschlag nennt Fundstelle, Abruf und Regel, fremder Text ist maskiert', () => {
  const html = suggestionList({ open: [item], gone: [{ product_id: 9, provider: 'A', name: 'Alt' }], products: [{ id: 5, label: 'A, Alt' }] });
  for (const part of ['&lt;i&gt;Basis', 'Basis | &lt;b&gt;', 'tariferkennung-v1', '2 von 11', '#/market-products/9', 'suggestions/3/decisions']) assert.ok(html.includes(part), part);
  assert.doesNotMatch(html, /<i>|<b>/);
  assert.match(suggestionList({ open: [], gone: [], products: [] }), /Kein Vorschlag offen/);
});

test('bei mehreren Gesellschaften ist keine vorgewählt', () => {
  assert.doesNotMatch(providerField(companies), / selected/);
  assert.match(providerField(companies.slice(0, 1)), /value="a" selected/);
  assert.match(providerField([]), /name="provider"/);
  assert.match(linkPanel({ ...product, provider_link: companies[0] }), /A&amp;B<\/strong>[^]*value="b" selected/);
});

test('vorbelegte Leistungen sind als Vorschlag erkennbar, Unklares ist nicht bekannt', () => {
  const html = confirmForm(product, topics, states);
  assert.match(html, /Noch nicht gespeichert/);
  assert.match(html, /name="state:abroad"[^>]*>[^]*?value="insured" selected/);
  assert.match(html, /name="state:favour"[^>]*>(?:(?!<\/select>)[^])*value="unknown" selected/);
  assert.doesNotMatch(html.slice(html.indexOf('name="state:injury"')), / selected/);
  assert.match(html, /value="1500,50"/);
  assert.doesNotMatch(confirmForm({ ...product, values: [{ topic: 'favour' }] }, topics, states), /value="unknown" selected/);
  assert.equal(confirmForm({ ...product, suggested: null }, topics, states), '');
  assert.doesNotMatch(confirmForm({ ...product, suggested: { ...suggested, gone: true, values: {} } }, topics, states), /<form/);
});

test('Bestätigung sendet nur gewählte Zeilen', () => {
  const form = [['source_id', '4'], ['url', 'u'], ['read_on', '2026-12-26'], ['snapshot_id', '8'], ['state:abroad', 'insured'], ['limit:abroad', '1500,50'], ['location:abroad', ' Zeile '],
    ['state:favour', 'unknown'], ['limit:favour', '5'], ['location:favour', 'Zeile'], ['state:injury', ''], ['limit:injury', ''], ['location:injury', '']];
  assert.deepEqual(confirmBody(form), { source_id: 4, url: 'u', read_on: '2026-12-26', snapshot_id: 8, values: [{ topic: 'abroad', state: 'insured', location: 'Zeile', limit: '1500.50' }, { topic: 'favour', state: 'unknown', location: 'Zeile' }] });
});

test('Quellen stehen nach Stand, Abruf nur bei Freigabe und ohne Sammelfreigabe', () => {
  const source = { id: 1, name: 'x', kind: 'product_page', url: 'https://markt.example/', kind_label: 'Seite', review: null, blocked: false, fetches: 0 };
  const review = { decision: 'approved', decision_label: 'Freigegeben', reason: 'r', robots: '', terms: '', recorded_at: '2026-12-26T10:00:00+00:00', recorded_by: 'b' };
  const state = { options: { robots: {}, terms: {}, decisions: {}, kinds: {} }, limits: {}, can_review: false, sources: [source, { ...source, id: 2, review }, { ...source, id: 3, review, blocked: true }], products: [], topics: [], states };
  const html = sourceGroups(state);
  assert.match(html, /Prüfung offen \(2\)[^]*Freigegeben \(1\)/);
  assert.deepEqual(html.match(/sources\/\d+\/fetches/g), ['sources/2/fetches']);
  assert.match(marketView(state), /data-claim="place-sources"/);
});
