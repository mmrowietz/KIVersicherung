/** Aufbereitung und Auswahl der Begründung, dazu die Seite des Katalogs. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { availableReasons, basisText, caseSummary, readReason, reasonDetails, reasonOptions, reasonPicker } from '../webapp/shared/case-preparation.mjs';
import { actionRequest, catalogView, gapCard, proposalForm, reasonCard } from '../webapp/internal-workspace/reason-catalog.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const reason = (code, text, fields = [], outcome = 'rejected') => ({ code, version: 1, event_code: 'claim_decision', outcome, title: `Titel ${code}`, text, fields, condition: '<i>', provisions: null });
const exclusion = { name: 'exclusion', label: 'Ausschluss', source: 'choice', kind: 'text' };
const preparation = { fingerprint: 'f', facts: [{ label: 'Schadentag', value: '<b>' }], deadlines: [{ label: 'Abschlag', day: '2026-02-02' }], questions: [],
  targets: [{ key: '1', label: 'Nr. 1', facts: [], questions: ['Höhe <offen>'], values: { limit: '100 EUR' }, choices: { exclusion: {} },
    suggestions: [{ code: 'over-limit', version: 1, event_code: 'claim_decision', outcome: 'partial', title: 'Grenze', why: 'Zu hoch.', favour: 'insurer' }] }],
  reasons: [reason('over-limit', 'Die Grenze ist {limit}, siehe {evidence}.', [{ name: 'evidence', label: 'Belege', source: 'person', kind: 'text' }], 'partial'),
    reason('no-value', 'Wegen {deductible}.'), reason('by-exclusion', 'Es gilt {exclusion}.', [exclusion]), reason('always', 'Kein Schaden.')] };

test('Die Aufbereitung zeigt Tatsachen, Fristen und offene Punkte maskiert', () => {
  assert.match(caseSummary(preparation), /Schadentag[^]*&lt;b&gt;[^]*Abschlag[^]*ab 2026-02-02/);
  assert.match(reasonPicker(preparation, '1', 'claim_decision'), /Höhe &lt;offen&gt;/);
  assert.equal(caseSummary(null), '');
});

test('Zur Wahl stehen nur Begründungen zum Ergebnis, die der Fall ausfüllen kann', () => {
  assert.deepEqual(availableReasons(preparation, '1', 'claim_decision', 'rejected').map((item) => item.code), ['always']);
  const filled = { ...preparation, targets: [{ ...preparation.targets[0], choices: { exclusion: { a: 'Vorsatz' } } }] };
  assert.deepEqual(availableReasons(filled, '1', 'claim_decision', 'rejected').map((item) => item.code), ['by-exclusion', 'always']);
  assert.match(reasonDetails(filled, '1', 'by-exclusion@1'), /<option value="a">Vorsatz/);
  assert.match(reasonOptions(preparation, '1', 'claim_decision', ''), /Zuerst die Entscheidung wählen/);
});

test('Vorschläge nennen Grund und Richtung, nichts ist vorausgewählt', () => {
  const html = reasonPicker(preparation, '1', 'claim_decision');
  assert.match(html, /data-suggestion="over-limit@1"[^]*Zulasten des Kunden\. Zu hoch\./);
  assert.doesNotMatch(html, /selected|checked/);
  assert.doesNotMatch(reasonPicker(preparation, '1', 'claim_decision', { outcome: 'full' }), /data-suggestion/);
});

test('Freitext erscheint erst nach „Keine Begründung passt“ und verlangt die Lücke', () => {
  assert.doesNotMatch(reasonPicker(preparation, '1', 'claim_decision'), /<textarea/);
  assert.match(reasonOptions(preparation, '1', 'claim_decision', 'rejected'), /value="free">Keine Begründung passt/);
  assert.match(reasonDetails(preparation, '1', 'free'), /reason\.1\.text[^]*required[^]*reason\.1\.missing[^]*required/);
  assert.match(reasonDetails(preparation, '1', 'over-limit@1'), /Die Grenze ist 100 EUR, siehe \[Belege\]\.[^]*&lt;i&gt;[^]*reason\.1\.field\.evidence/);
  assert.equal(reasonDetails(preparation, '1', ''), '');
});

test('Die Wahl geht mit Kennung, Fassung und Angaben an den Server', () => {
  assert.equal(readReason(new Map(), '1'), null);
  assert.deepEqual(readReason(new Map([['reason.1', 'a-b@12'], ['reason.1.field.share', ' 50 '], ['reason.11.field.share', '7']]), '1'), { code: 'a-b', version: 12, fields: { share: '50' } });
  assert.equal(basisText({ code: 'a', title: 'Titel', version: 2, suggested: 1 }), 'Katalog: Titel, Fassung 2, war vorgeschlagen');
  assert.match(basisText({ code: null }), /Freitext/);
  assert.equal(basisText(null), '');
});

const events = [{ code: 'claim_decision', label: 'Entscheidung', outcomes: [{ code: 'full', label: 'Leistung' }], placeholders: [{ name: 'limit', label: '<Grenze>', auto: true }] }];
const entry = { id: 4, code: 'a-b', version: 2, event_code: 'claim_decision', outcome: 'full', title: '<Titel>', text: '<Text>', provisions: null, condition: null, recorded_by: 'eva',
  recorded_at: '2026-12-27T10:00:00+00:00', state: 'proposed', state_label: 'Vorschlag', outcome_label: 'Leistung', used: 3, suggested: 1, note: null, decided_at: null };
const gap = { id: 9, event_code: 'claim_decision', outcome: 'full', outcome_label: 'Leistung', text: 'Text <b>', missing: 'Fehlt <i>', claim_number: 'SCH-1', policy_id: 'p', recorded_by: 'eva', recorded_at: entry.recorded_at };

test('Nur die Rolle legal sieht Freigabe, Ablehnung und Außerkraftsetzen', () => {
  assert.deepEqual(areaLocation('/intern', '#/decision-reasons'), { area: 'internal', page: 'decision-reasons' });
  assert.equal(areaLocation('/kundenportal', '#/decision-reasons').page, 'not-found');
  assert.match(reasonCard(entry, events, true), /&lt;Titel&gt;[^]*data-reason-action="release"[^]*data-reason-action="reject"/);
  assert.doesNotMatch(reasonCard(entry, events, false), /data-reason-action/);
  const released = { ...entry, state: 'released', state_label: 'Freigegeben', decided_at: entry.recorded_at, decided_by: 'ben' };
  assert.match(reasonCard(released, events, true), /data-reason-action="propose"[^]*data-reason-action="retire"/);
  assert.doesNotMatch(reasonCard(released, events, false), /"retire"/);
});

test('Ein Freitext wird nie als Vorlage übernommen', () => {
  const html = gapCard(gap, events);
  assert.match(html, /Fehlt &lt;i&gt;[^]*data-gap="9"[^]*data-reason-action="dismiss"/);
  assert.match(html, /<textarea name="text"[^>]*><\/textarea>/);
  const page = catalogView({ reasons: [entry], gaps: [gap], totals: { used: 4, suggested: 1, free_text: 1 }, events, can_decide: true });
  assert.match(page, /Begründete Entscheidungen: 4[^]*Wartet auf Freigabe \(1\)[^]*\(1\)[^]*Keine Begründung freigegeben/);
  assert.match(proposalForm(events, entry), /name="code" value="a-b"[^]*&lt;Text&gt;[^]*\{limit\}[^]*&lt;Grenze&gt;, trägt die App ein/);
});

test('Jede Handlung geht an ihre Route', () => {
  const form = new Map([['target', 'claim_decision/full'], ['code', ' a-b '], ['title', 'T'], ['text', 'X'], ['condition', ' C '], ['provisions', '§ 1']]);
  assert.deepEqual(actionRequest('propose', form, { gap: '9' }), ['/api/internal/decision-reasons', { code: 'a-b', event_code: 'claim_decision', outcome: 'full', title: 'T', text: 'X', condition: 'C', provisions: '§ 1', gap: 9 }]);
  assert.deepEqual(actionRequest('release', new Map(), { number: '4' }), ['/api/internal/decision-reasons/4/release', {}]);
  assert.deepEqual(actionRequest('dismiss', new Map([['note', ' x ']]), { number: '9' }), ['/api/internal/decision-reasons/gaps/9/dismiss', { note: 'x' }]);
});
