import test from 'node:test';
import assert from 'node:assert/strict';
import { controls, deviationList, figureTable, oversightRequest, oversightView, processCard, sampleCard } from '../webapp/internal-workspace/oversight.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const figures = { runs: 4, seconds: 0.5, failed: 0, cases: 8, without_person: 87.5, pauses: 1, releases: 0, samples: { correct: 2, deviation: 1, open: 1 } };
const process = { code: 'dunning', title: 'Mahnen', purpose: '<Zweck>', held: 'Es entsteht keine Mahnung.', page: '#/policies', provisions: '§ 38 VVG', opinions: ['B13'], ruleset: 'dunning-v2',
  decides: true, state: 'running', state_label: 'Läuft', owner: null, switch: null, release: { ruleset: 'dunning-v2', origin: 'initial' }, waiting: null, can_control: true, figures };

test('Seite gehört nur zur internen Steuerung', () => {
  assert.deepEqual(areaLocation('/intern', '#/oversight'), { area: 'internal', page: 'oversight' });
  assert.equal(areaLocation('/kundenportal', '#/oversight').page, 'not-found');
  assert.equal(areaLocation('/technik', '#/oversight').page, 'not-found');
});

test('Schalter und Zuständige erscheinen nur mit dem passenden Recht', () => {
  assert.match(controls(process, ['anna'], true), /data-oversight="owner"[\s\S]*data-oversight="pause"/);
  assert.doesNotMatch(controls(process, ['anna'], false), /data-oversight="owner"/);
  assert.equal(controls({ ...process, can_control: false }, ['anna'], false), '');
  assert.match(controls({ ...process, state: 'paused' }, [], false), /data-oversight="resume"/);
});

test('Folgenabschätzung wird nur bei Entscheidungen über Kunden verlangt', () => {
  const open = { ...process, state: 'unreleased' };
  assert.match(controls(open, [], false), /name="impact"/);
  assert.doesNotMatch(controls({ ...open, decides: false }, [], false), /name="impact"/);
});

test('Angehaltener Ablauf nennt wartende Fälle und den Arbeitsbereich', () => {
  const html = processCard({ ...process, state: 'paused', state_label: 'Angehalten', waiting: 3 }, [], false);
  assert.match(html, /Wartende Fälle: 3/);
  assert.match(html, /href="#\/policies"/);
  assert.match(html, /&lt;Zweck&gt;/);
  assert.doesNotMatch(processCard(process, [], false), /Wartende Fälle/);
});

test('Kennzahlen, Abweichungen und Stichproben', () => {
  const table = figureTable({ dunning: 'Mahnen' }, { dunning: figures, 'legal-updates': { ...figures, cases: null, without_person: null, runs: null, seconds: null, failed: null } });
  assert.match(table, /87,5 %/);
  assert.match(table, /1 von 3, 1 offen/);
  assert.match(table, /legal-updates<\/th><td>–<\/td><td>–<\/td><td>–<\/td>/);
  assert.match(deviationList([{ label: 'Vorschläge', decided: 4, deviating: 1, share: 25 }, { label: 'Texte', decided: 0, deviating: 0, share: null }]), /1 von 4 \(25 %\)[\s\S]*noch keine Entscheidung/);
  const sample = { id: 7, title: 'Mahnen', drawn_on: '2027-01-02', decided_at: '2027-01-01T10:00:00+00:00', decision: null, summary: '<Mahnung>', policy_id: 'p1' };
  assert.match(sampleCard(sample), /&lt;Mahnung&gt;[\s\S]*data-oversight="review" data-target="7"/);
  assert.doesNotMatch(sampleCard({ ...sample, outcome: 'correct', outcome_label: 'Richtig entschieden', reviewed_at: '2027-01-03T10:00:00+00:00', reviewed_by: 'anna' }), /<form/);
});

test('Übersicht stellt angehaltene Abläufe voran', () => {
  const html = oversightView({ processes: [process, { ...process, code: 'mailbox', title: 'Postfach', state: 'paused', state_label: 'Angehalten' }], samples: [], deviations: [], reports: [],
    days: 90, sample_rules: { version: 'v1', percent: 5 }, staff: [], can_assign: false });
  assert.match(html, /Entscheiden gerade nichts \(1\)[\s\S]*Postfach[\s\S]*Laufende Abläufe \(1\)/);
  assert.match(html, /2 Abläufe haben noch keine verantwortliche Person/);
});

test('Formulare senden nur die vorgesehenen Angaben', () => {
  assert.deepEqual(oversightRequest('pause', 'dunning', new Map([['reason', ' Fehler ']])), ['/api/internal/oversight/processes/dunning/pause', { reason: 'Fehler' }]);
  assert.deepEqual(oversightRequest('release', 'mailbox', new Map([['ruleset', 'v2'], ['test', 'ok']]))[1], { ruleset: 'v2', test: 'ok' });
  assert.deepEqual(oversightRequest('release', 'dunning', new Map([['ruleset', 'v2'], ['test', 'ok'], ['impact', 'keine']]))[1], { ruleset: 'v2', test: 'ok', impact: 'keine' });
  assert.deepEqual(oversightRequest('review', '7', new Map([['outcome', 'correct'], ['note', '']])), ['/api/internal/oversight/samples/7/review', { outcome: 'correct' }]);
});

test('Ein fehlender Nachweis sperrt die Freigabe und nennt den Grund', () => {
  const waiting = { ...process, state: 'unreleased', state_label: 'Nicht freigegeben', waiting: null, can_control: true };
  const blocked = processCard({ ...waiting, evidence: { blocked: 'Falsche <Zusage>', lines: ['45 Fälle'] } }, [], false);
  assert.match(blocked, /45 Fälle[^]*Falsche &lt;Zusage&gt;/);
  assert.doesNotMatch(blocked, /data-oversight="release"/);
  assert.match(processCard({ ...waiting, evidence: { blocked: null, lines: ['45 Fälle'] } }, [], false), /45 Fälle[^]*data-oversight="release"/);
});
