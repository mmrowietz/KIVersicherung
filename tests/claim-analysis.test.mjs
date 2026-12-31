import test from 'node:test';
import assert from 'node:assert/strict';
import { analysisSection, reviewBody } from '../webapp/internal-workspace/claim-analysis.mjs';

const feature = { id: 4, code: 'object', label: 'Betroffene Sache', value: 'third_party', value_label: 'Fremde <Sache>', stated: true, confidence: 'Hoch', source: 'A1', quote: '<b>ihre Vase</b>', review: null,
  choices: [{ code: 'borrowed', label: 'Geliehene Sache' }, { code: 'not_stated', label: 'Nicht angegeben' }], terms: [] };
const silent = { ...feature, id: 5, label: 'Vorsatz', stated: false, quote: null };
const opinion = { id: 6, code: 'coverage_opinion', label: 'Deckung', value: 'unclear', value_label: 'Unklar', confidence: 'Gering', explanation: '<i>Grund</i>', open_questions: ['Wem gehört <sie>?'], review: null,
  choices: [{ code: 'covered', label: 'Gedeckt' }], terms: [{ id: 'x', coverage: 'Sachschäden', kind: 'exclusion', effect: 'Schließt aus', quote: 'Kein <Schutz>', reasoning: 'Weil' }] };
const run = { id: 1, outcome: 'completed', outcome_label: 'Vollständig', detail: '', extraction_model: 'm <1>', coverage_model: 'm <1>', ruleset: 'schadenauswertung-v1', recorded_by: 'anna', finished_at: '2026-12-31T10:00:00+00:00',
  erased: false, outdated: false, items: [{ position: 1, damage_label: 'Sachschaden', features: [feature, silent], opinion, summary: { rule_label: 'Gedeckt', coverages: ['Sachschäden'], missing: ['Vorsatz'], contradictions: ['Dialog <widerspricht>'] } }] };
const data = { obstacle: '', may_act: true, waiting: false, ready: true, hint: '', run: null };

test('Start verlangt die Bestätigung und nennt jedes Hindernis', () => {
  assert.match(analysisSection(data), /name="invented" required[^]*erfunden[^]*Auswerten/);
  for (const [changes, text] of [[{ obstacle: 'Gesundheit <x>' }, /Gesundheit &lt;x&gt;/], [{ ready: false, hint: 'Nicht <gemessen>' }, /Nicht &lt;gemessen&gt;/], [{ may_act: false }, /in Prüfung hat/], [{ waiting: true }, /läuft oder wartet/]]) {
    const html = analysisSection({ ...data, ...changes });
    assert.match(html, text);
    assert.doesNotMatch(html, /data-analysis-start/);
  }
});

test('Vorschläge zeigen Textstelle, Bestimmung, Fragen und Widersprüche, alles maskiert', () => {
  const html = analysisSection({ ...data, run });
  assert.match(html, /Dialog &lt;widerspricht&gt;[^]*Es fehlen: Vorsatz[^]*&lt;i&gt;Grund[^]*Schließt aus[^]*Ausschluss[^]*Kein &lt;Schutz&gt;[^]*Wem gehört &lt;sie&gt;[^]*Fremde &lt;Sache&gt;[^]*&lt;b&gt;ihre Vase[^]*Nicht angegeben: Vorsatz/);
  assert.doesNotMatch(html, /<b>ihre|<i>Grund|data-analysis-start/);
  assert.equal(html.match(/data-analysis-review/g).length, 4);
  assert.match(html, /ändern nichts am Schaden/);
});

test('Ohne Prüfung keine Formulare, nach Löschung keine Vorschläge, veraltet lässt sich neu auswerten', () => {
  assert.doesNotMatch(analysisSection({ ...data, may_act: false, run }), /<form/);
  assert.match(analysisSection({ ...data, run: { ...run, outdated: true } }), /Neu auswerten[^]*Veraltet/);
  assert.match(analysisSection({ ...data, run: { ...run, erased: true, outdated: true, items: [] } }), /sind gelöscht/);
  const failed = analysisSection({ ...data, run: { ...run, outcome: 'failed', outcome_label: 'Gescheitert', detail: 'Ausfall <x>', items: [] } });
  assert.match(failed, /Neu auswerten[^]*Gescheitert[^]*Ausfall &lt;x&gt;/);
});

test('Eine Prüfung steht mit Person und richtigem Wert dabei und lässt sich ändern', () => {
  const review = { outcome: 'corrected', label: 'Berichtigt', value: 'borrowed', value_label: 'Geliehene Sache', reason: 'War <geliehen>', recorded_by: 'anna', recorded_at: '2026-12-31T10:00:00+00:00' };
  const html = analysisSection({ ...data, run: { ...run, items: [{ ...run.items[0], features: [{ ...feature, review }] }] } });
  assert.match(html, /Berichtigt von anna[^]*richtig ist „Geliehene Sache“[^]*War &lt;geliehen&gt;/);
});

test('Das Formular liefert Übernehmen, Berichtigen und Verwerfen', () => {
  const form = (values) => new Map(Object.entries({ finding_id: '4', ...values }));
  assert.deepEqual(reviewBody(form({ outcome: 'accepted' })), { finding_id: 4, outcome: 'accepted' });
  assert.deepEqual(reviewBody(form({ choice: 'borrowed', reason: 'R' })), { finding_id: 4, outcome: 'corrected', value: 'borrowed', reason: 'R' });
  assert.deepEqual(reviewBody(form({ choice: '-', reason: 'R' })), { finding_id: 4, outcome: 'rejected', reason: 'R' });
});
