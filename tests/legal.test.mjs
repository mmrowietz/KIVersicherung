import test from 'node:test';
import assert from 'node:assert/strict';
import { actPage, legalHref, overviewPage, provisionList, provisionPage, validity, wordingText } from '../webapp/internal-workspace/legal.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const base = { id: 'muster', abbreviation: 'MusterG <b>', name: 'Mustergesetz', jurisdiction: 'DE', note: '', url: 'https://example.invalid/',
  binding: { code: 'direct', label: 'Unmittelbar geltend', meaning: 'Gesetz' }, failure: null };
const version = (id, state, valid_from, more = {}) => ({ id, state, valid_from, valid_from_basis: 'source', recorded_at: '2026-12-24T10:00:00+00:00',
  status: '', title: 'Titel', provisions: 2, changes: null, ...more });

test('Rechtsdatenbank ist nur intern erreichbar, auch mit Rechtsakt, Stand und Vorschrift', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/vvg/p28'), { area: 'internal', page: 'legal', act: 'vvg', on: undefined, key: 'p28' });
  assert.equal(areaLocation('/intern', '#/legal/idd/stand/2027-01-30').on, '2027-01-30');
  assert.equal(areaLocation('/intern', legalHref()).page, 'legal');
  assert.equal(areaLocation('/', '#/legal/vvg').redirect, '/intern#/legal/vvg');
  for (const area of ['/technik', '/kundenportal']) assert.equal(areaLocation(area, '#/legal').page, 'not-found');
  assert.equal(areaLocation('/intern', '#/legal/vvg/../x').page, 'not-found');
});

test('Übersicht trennt Rechtsräume und zeigt fehlende und gescheiterte Abrufe', () => {
  const acts = [{ ...base, current: version(1, 'current', '2026-01-01', { valid_from_basis: 'observed' }), future: 1, succeeded_at: '2026-12-24T1',
    failure: { recorded_at: '2026-12-25T1', detail: 'x' } }, { ...base, id: 'eu-akt', jurisdiction: 'EU', current: null, future: 0, succeeded_at: null }];
  const html = overviewPage({ acts, sources: [{ name: 'Quelle', coverage: 'Alles', terms: 'Frei.', gaps: 'Keine' }] });
  assert.match(html, /Deutsches Recht[^]*MusterG &lt;b&gt;[^]*erfasst am 2026-01-01[^]*1 künftige Fassung[^]*gescheitert am 2026-12-25[^]*Europäischen Union[^]*Noch nicht abgerufen/);
  assert.match(html, /nicht juristisch geprüft/);
  assert.doesNotMatch(html, /Bestand ist leer/);
  assert.match(overviewPage({ acts: [acts[1]], sources: [] }), /Bestand ist leer/);
});

test('Rechtsakt nennt Änderungen je Fassung und verlinkt andere Stände', () => {
  const current = version(1, 'current', '2025-01-01');
  const act = { ...base, version: current, provisions: [{ key: 'p1', label: '§ 1', title: 'Zweck' }, { key: 'p2', label: '§ 2', title: 'Frist' }],
    versions: [version(3, 'future', '2027-01-30', { changes: { added: 1, changed: 2, removed: 0 } }), current] };
  const html = actPage(act);
  assert.match(html, /#\/legal\/muster\/stand\/2027-01-30">ab 2027-01-30[^]*Künftig[^]*1 neu, 2 geändert[^]*Erste gespeicherte Fassung/);
  assert.match(html, /Vorschriften, Fassung vom 2025-01-01/);
  assert.match(provisionList(act, 'frist'), /1 Vorschrift<[^]*#\/legal\/muster\/p2/);
  assert.match(actPage({ ...act, version: null, provisions: [] }), /keine Fassung gespeichert/);
  assert.match(actPage({ ...act, version: null, versions: [], provisions: [] }), /noch nicht abgerufen/);
});

test('Vorschrift zeigt jeden Wortlaut und markiert geänderte Absätze', () => {
  assert.equal(wordingText('a\n<b>', 'a'), '<p>a</p><p><mark>&lt;b&gt;</mark></p>');
  assert.doesNotMatch(wordingText('a'), /mark/);
  const wording = (id, text, versions) => ({ id, label: id ? '§ 1' : '', title: id ? 'Zweck' : '', text, note: '', versions });
  const html = provisionPage({ ...base, key: 'p1', wordings: [wording(null, '', [version(3, 'future', '2028-01-01')]),
    wording(2, 'Neu', [version(2, 'current', '2026-01-01')]), wording(1, 'Alt', [version(1, 'past', '2025-01-01')])] });
  assert.match(html, /<h1>§ 1 MusterG &lt;b&gt;<\/h1>[^]*Künftig[^]*nicht enthalten[^]*Geltend[^]*<mark>Neu<\/mark>[^]*Früher[^]*<p>Alt<\/p>/);
  assert.equal(validity(version(1, 'past', '2025-01-01')), 'Fassung vom 2025-01-01');
});
