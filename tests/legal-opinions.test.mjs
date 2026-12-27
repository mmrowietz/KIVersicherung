import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { ratingText, settled } from '../webapp/shared/opinions.mjs';
import { cited, levelChart, opinionPage, opinionsPage, opinionTable } from '../webapp/internal-workspace/legal-opinions.mjs';

const levels = [['0', 'Kein Mensch'], ['2', 'In bestimmten Fällen'], ['open', 'Ungeklärt']].map(([id, label]) => ({ id, label, description: `Heißt ${label}` }));
const event = { code: 'payment', label: 'Zahlung <b>', state: 'implemented', level: levels[1] };
const opinion = { code: 'B12', title: 'Rechnung <i>', kind: { id: 'existing', label: 'Vorhandener Prozess' }, area: 'billing', start: '§ 38 VVG', state: { id: 'released', label: 'Freigegeben' },
  obstacle: '', waiting: 7, short_answer: 'Nur teilweise [1].', certainty: null, recorded_at: '2026-12-27T10:00:00+00:00', levels: ['2'], events: [event] };
const missing = { ...opinion, code: 'N1', title: 'Rückversicherung', kind: { id: 'missing', label: 'Fehlender Prozess' }, area: 'company', state: { id: 'blocked', label: 'Nicht übernommen' },
  obstacle: 'Zitat <falsch>', waiting: null, short_answer: '', recorded_at: null, levels: [], events: [] };
const data = { notice: 'KI-erstellt', opinions: [opinion, missing], levels, kinds: { existing: 'Vorhandener Prozess', missing: 'Fehlender Prozess' }, area_labels: { billing: 'Rechnung', company: 'Unternehmen' },
  areas: [{ id: 'billing', label: 'Rechnung', counts: { 0: 0, 2: 1, open: 0, none: 3 } }] };
const source = { number: 1, source: 'provision', act: 'vvg', key: 'p38', name: '§ 38 VVG', quote: 'Zeile <1>\nZeile 2', direction: { id: 'supports', label: 'Stützt' } };
const version = { id: 5, state: { id: 'proposed', label: 'Vorschlag' }, certainty: { id: 'high', label: 'Gut belegt' }, reasons: ['Neue <Entscheidung>'], broken: false, reservation: ['G1 Grundlage'], basis: [{ code: 'G1', title: 'Grundlage' }],
  short_answer: 'Nur teilweise [1].', question: 'Ist das so?', facts: 'Sachverhalt', counter: 'Gegenargument', minimum: 'Eine Person', own_rules: '', changes: '', open_points: '', sections: [{ title: 'Wortlaut', text: 'Text', result: 'Ergebnis' }],
  ratings: [{ event: 'payment', title: 'Zahlung', level: levels[1], reason: 'Weil [1].', provisions: [{ act: 'vvg', key: 'p38', label: '§ 38 VVG' }] }], sources: [source], decisions: [], actor: 'Claude', model: 'm', ruleset: 'r', written_on: '2026-12-20', recorded_at: '2026-12-27T10:00:00+00:00' };

test('Adressen führen zur Übersicht und zum Gutachten', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/gutachten'), { area: 'internal', page: 'legal', opinions: true, id: undefined });
  assert.deepEqual(areaLocation('/intern', '#/legal/gutachten/B12'), { area: 'internal', page: 'legal', opinions: true, id: 'B12' });
});

test('Belegnummern sind anwählbar, fremder Text bleibt Text', () => {
  assert.match(cited('Siehe [2] <b>.'), /^<p>Siehe <button[^>]*data-source="2"[^>]*>\[2\]<\/button> &lt;b&gt;\.<\/p>$/);
});

test('Diagramm nennt jede Zahl auch als Tabelle', () => {
  const html = levelChart(data.areas, levels);
  assert.match(html, /Rechnung\. In bestimmten Fällen: 1, Noch kein Gutachten: 3/);
  assert.match(html, /<td>Rechnung<\/td><td>0<\/td><td>1<\/td><td>0<\/td><td>3<\/td>/);
});

test('Übersicht zeigt Stand, Hindernis und wartende Fassung, Filter grenzen ein', () => {
  const html = opinionsPage(data);
  assert.match(html, /1 von 2 Gutachten sind übernommen[^]*Nicht übernommen[^]*Zitat &lt;falsch&gt;[^]*B12 Rechnung &lt;i&gt;[^]*Nur teilweise\.[^]*Neue Fassung wartet/);
  for (const filter of [{ area: 'billing' }, { level: '2' }, { state: 'released' }, { kind: 'existing' }, { query: 'zahlung' }]) {
    assert.match(opinionTable(data, filter), /B12/);
    assert.doesNotMatch(opinionTable(data, filter), /N1 /);
  }
  assert.match(opinionTable(data, { level: 'none' }), /N1 /);
  assert.match(opinionTable(data, { query: 'nichts davon' }), /Kein Gutachten passt/);
});

test('Gutachten zeigt Einstufung, Belege und Vorbehalt, Freigabe nur mit Rolle', () => {
  const page = { ...opinion, notice: 'KI-erstellt', area_label: 'Rechnung', versions: [version], can_decide: true };
  const html = opinionPage(page);
  assert.match(html, /nicht juristisch geprüft[^]*Neue &lt;Entscheidung&gt;[^]*Unter Vorbehalt[^]*technik#\/processes\/vorgaenge\/payment[^]*#\/legal\/vvg\/p38[^]*data-number="1"[^]*Zeile &lt;1&gt;[^]*data-release="5">Freigeben/);
  assert.doesNotMatch(opinionPage({ ...page, can_decide: false }), /data-release|data-reject/);
  assert.doesNotMatch(opinionPage({ ...page, versions: [{ ...version, broken: true }] }), /data-release/);
  assert.match(opinionPage({ ...page, versions: [version, { ...version, id: 4, state: { id: 'rejected', label: 'Abgelehnt' } }] }), /Frühere Fassungen \(1\)/);
});

test('ohne Text stehen Ausgangspunkt, Hindernis und Vorgänge da', () => {
  const html = opinionPage({ ...missing, events: [event], notice: '', area_label: 'Unternehmen', versions: [], can_decide: true });
  assert.match(html, /nicht übernommen: Zitat &lt;falsch&gt;[^]*Ausgangspunkt der Prüfung: § 38 VVG[^]*Zahlung &lt;b&gt;/);
});

test('andere Seiten nennen Stufe und Gutachten, ein freigegebenes geht vor', () => {
  assert.match(ratingText(data, 'payment'), /In bestimmten Fällen[^]*\/intern#\/legal\/gutachten\/B12[^]*Freigegeben/);
  assert.match(ratingText(null, 'payment'), /nicht abrufbar/);
  assert.equal(settled(data, ['payment']), true);
  assert.equal(settled(data, ['payment', 'fehlt']), false);
  assert.equal(settled({ opinions: [{ ...opinion, state: { id: 'proposed' } }] }, ['payment']), false);
});
