import test from 'node:test';
import assert from 'node:assert/strict';
import { actPage, legalHref, overviewPage, provisionList, provisionPage, validity, wordingText } from '../webapp/internal-workspace/legal.mjs';
import { decisionCard, decisionHref, decisionList, decisionOverview, decisionPage } from '../webapp/internal-workspace/legal-decisions.mjs';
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
  const acts = [{ ...base, current: version(1, 'current', '2026-01-01', { valid_from_basis: 'observed' }), future: 1, succeeded_at: '2026-12-24T10:00:00+00:00',
    failure: { recorded_at: '2026-12-25T10:00:00+00:00', detail: 'x' } }, { ...base, id: 'eu-akt', jurisdiction: 'EU', current: null, future: 0, succeeded_at: null }];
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

const decision = { id: 'KORE1', court: 'BGH', panel: '4. Zivilsenat', kind: 'Urteil', decided_on: '2026-11-11', file_numbers: 'IV ZR 1/26', ecli: 'ECLI:X', url: 'https://example.invalid/',
  title: 'Titel <b>', lead: '', recorded_at: '2026-12-24T10:00:00+00:00', withdrawn_at: null };

test('Entscheidungen haben eigene Adressen', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/entscheidungen'), { area: 'internal', page: 'legal', decisions: true, id: undefined });
  assert.equal(areaLocation('/intern', decisionHref('KORE1')).id, 'KORE1');
  assert.equal(areaLocation('/technik', '#/legal/entscheidungen').page, 'not-found');
});

test('Liste nennt Fundstellen, Zweifel und blättert', () => {
  const card = decisionCard({ ...decision, given: true, places: Array.from({ length: 10 }, (_, i) => `Rn. ${i + 1}`), unclear: ['Zitiert eine frühere Fassung.'] });
  assert.match(card, /entscheidungen\/KORE1">BGH Urteil vom 2026-11-11 · IV ZR 1\/26[^]*Titel &lt;b&gt;[^]*Als Norm der Entscheidung angegeben · Zitiert in Rn. 1[^]*und 2 weiteren Stellen[^]*Unklar[^]*frühere Fassung/);
  const list = decisionList({ decisions: [decision], total: 60, page: 3, size: 25 }, 'leer');
  assert.match(list, /60 Entscheidungen[^]*data-page="2">[^]*Seite 3 von 3[^]*data-page="4" disabled/);
  assert.equal(decisionList({ decisions: [], total: 0, page: 1, size: 25 }, 'leer'), '<p>leer</p>');
  assert.doesNotMatch(decisionList({ decisions: [decision], total: 1, page: 1, size: 25 }, ''), /db-pagination/);
});

test('Entscheidung zeigt Randnummern, verlinkt sichere Vorschriften und kennzeichnet unklare', () => {
  const entry = (more) => ({ act: 'vvg', key: 'p28', name: '§ 28 VVG', given: false, unclear: '', known: true, labels: [], ...more });
  const passages = [{ section: 'Titelzeile', number: '', text: 'x' }, { section: 'Tenor', number: '', text: 'Abgewiesen.' }, { section: 'Gründe', number: '1', text: 'a\n<b>' }];
  const html = decisionPage({ ...decision, passages, citations: [entry({ given: true }), entry({ name: '§ 5a VVG', known: false, unclear: 'Alt.' }), entry({ name: '§ 999 VVG', known: false })] });
  assert.match(html, /<a href="#\/legal\/vvg\/p28">§ 28 VVG \(Norm der Entscheidung\)<\/a>[^]*§ 5a VVG[^]*Unklar[^]*Alt\.[^]*§ 999 VVG[^]*nicht im Bestand/);
  assert.match(html, /<h2>Tenor<\/h2>[^]*<h2>Gründe<\/h2>[^]*id="rn-1"[^]*<p>a<\/p><p>&lt;b&gt;<\/p>/);
  assert.match(decisionPage({ ...decision, passages: [], citations: [] }), /keinen deutschen Text/);
  const gone = decisionPage({ ...decision, withdrawn_at: '2026-12-25T10:00:00+00:00', passages: [], citations: [entry()] });
  assert.match(gone, /zurückgezogen[^]*2026-12-25/);
  assert.doesNotMatch(gone, /Genannte Vorschriften/);
});

test('Übersicht der Rechtsprechung zeigt Bestand und gescheiterte Läufe', () => {
  const last = { recorded_at: '2026-12-24T10:00:00+00:00', result: 'failed', detail: 'Zeit <x>' };
  assert.match(decisionOverview({ courts: [{ court: 'BGH', count: 3 }], runs: [{ source: 'Bund', last }, { source: 'EU', last: null }] }), /BGH: 3[^]*2026-12-24 gescheitert\. Zeit &lt;x&gt;/);
  assert.match(decisionOverview({ courts: [], runs: [] }), /Noch keine Entscheidungen/);
});
