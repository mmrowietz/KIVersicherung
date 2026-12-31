import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { applicationSection, budgetSection, chosenModel, costSection, modelsPage, pathSection, switchSection } from '../webapp/technical-workspace/ai-models.mjs';
import { adoptionSection } from '../webapp/shared/cross-tests.mjs';
import { measurementSection } from '../webapp/shared/model-measurements.mjs';
import { releaseCard, releasePage } from '../webapp/internal-workspace/legal-ai-releases.mjs';
import { pathCard, pathsPage } from '../webapp/internal-workspace/legal-ai-paths.mjs';

const figures = { cases: 13, correct: 0.9496, usable: 0.995, careful: 1, first: 0.9, invented: 1, unchecked: 0, milliseconds: 26000, cost_usd: 0.4, wrong: [{ id: 'fall <1>', expected: 'unclear', result: null }] };
const newest = { id: 7, start: 9, recorded_at: '2026-12-31T10:00:00+00:00', result: 'failed', result_label: 'Nicht bestanden', detail: '', answered: 13, planned: 13, figures };
const measuredModel = { path: 'rented', path_name: 'Gemietet', model: 'm <b>', configured: true, state: { id: 'none', label: 'Nicht freigegeben' }, newest, finished: newest, count: 2, releasable: false };
const measurements = { limits: { correct: 0.95, usable: 0.99, careful: 1 }, busy: false,
  applications: [{ id: 'legal-review', name: 'Prüfaufträge', basis: { ruleset: 'r1', cases: 'c1', rules: 'f2' }, former: 3, cases: 13, unchecked: 0, models: [measuredModel, { ...measuredModel, model: 'ungemessen', newest: null, finished: null, count: 0 }] }],
  choices: [{ path: 'rented', path_name: 'Gemietet', model: 'm <b>', priced: false, obstacle: '' }, { path: 'mistral', path_name: 'Mistral, direkt', model: 'mistral-5-flash', priced: true, obstacle: 'Zugang <fehlt>' }] };

const data = {
  switches: [{ id: 'external', name: 'Externe <KI>', text: 'Schnittstellen', enabled: false }, { id: 'own', name: 'Eigener Modellserver', text: 'Selbst betrieben', enabled: true }],
  switch_changes: [{ switch: 'own', enabled: 1, actor: 'tina', reason: '<b>Test</b>', recorded_at: '2026-12-31T10:00:00+00:00' }],
  limit: 25, spent: 12.5, limit_changes: [], highest_limit: 1000, can_set_budget: false, checked: '2026-12-31',
  providers: [{ id: 'mistral', name: 'Mistral', address: 'api.mistral.ai', has_key: false, installed: false, access: 'MISTRAL_API_KEY', models: [{ name: 'mistral-5-flash', prices: [0.21, 0.6] }] }],
  own: { model: 'testmodell · Q4', place: 'Gemieteter Rechner', problem: '' }, paths_checked: '2026-12-31', measurements, benchmarks: { 'legal-review': [], prediction: [] },
  names: { 'legal-review': 'Prüfaufträge', mistral: 'Mistral, direkt', rented: 'Gemietet' }, assignment_changes: [],
  paths: [{ id: 'rented', place: 'rented', state: null, notes: [] }, { id: 'mistral', name: 'Mistral, direkt', place: 'external', region: 'Welt <i>', retention: 'Keine', notes: ['Training abschalten'], state: { id: 'none', label: 'Nicht freigegeben' }, review: null }],
  costs: [{ application: 'legal-review', path: 'mistral', calls: 3, cost_usd: 0.5 }, { application: 'legal-review', path: 'rented', calls: 1, cost_usd: null }],
  applications: [{ id: 'legal-prediction', name: 'Vorhersage', measuring: true, state: 'Misst Modelle', data_class: 'Öffentlich', choices: [] },
    { id: 'legal-review', name: 'Prüfaufträge', measuring: false, ready: true, state: 'Bereit.', data_class: 'Intern', assigned: { path: 'rented', path_name: 'Gemietet', model: 'm "Q4"' },
      choices: [{ path: 'rented', path_name: 'Gemietet', model: 'm "Q4"', obstacles: [] }, { path: 'mistral', path_name: 'Mistral, direkt', model: 'mistral-5-flash', obstacles: ['Rechtsprüfung <b>offen</b>', 'Nicht gemessen'] }] }],
};

test('die Seite gehört nur zum technischen Arbeitsplatz', () => {
  assert.equal(areaLocation('/technik', '#/ai-models').page, 'ai-models');
  assert.equal(areaLocation('/intern', '#/ai-models').page, 'not-found');
  assert.equal(areaLocation('/', '#/ai-models').redirect, '/technik#/ai-models');
  assert.ok(technicalLinks.some(([page]) => page === 'ai-models'));
});

test('jeder Schalter zeigt seinen Zustand und bietet nur den Wechsel an', () => {
  const section = switchSection(data);
  assert.match(section, /data-switch="external" data-enable="true"[^]*Externe &lt;KI&gt; <span class="badge">Aus<[^]*Einschalten/);
  assert.match(section, /data-switch="own" data-enable="false"[^]*<span class="badge">An<[^]*Ausschalten/);
  assert.match(section, /&lt;b&gt;Test/);
  assert.equal(section.match(/name="reason"[^>]*required/g).length, 2);
});

test('das Budget ändert nur, wer darf, und eine Grenze von 0 gilt als ausgeschöpft', () => {
  assert.match(budgetSection(data), /12,50 \$ von 25,00 \$[^]*nur die Geschäftsleitung/);
  assert.doesNotMatch(budgetSection(data), /data-budget/);
  assert.match(budgetSection({ ...data, can_set_budget: true }), /data-budget[^]*max="1000"/);
  assert.match(budgetSection({ ...data, limit: 0, spent: 0 }), /max="1" value="1"/);
});

test('Anbieter nennen, was fehlt, und die Seite fragt nie nach Schlüsseln', () => {
  assert.match(pathSection(data), /testmodell · Q4 \(Gemieteter Rechner\)[^]*Zugang fehlt \(<code>MISTRAL_API_KEY<\/code>\)<br>Paket fehlt[^]*Nicht freigegeben[^]*Welt &lt;i&gt;[^]*0,21 \/ 0,60[^]*Training abschalten/);
  assert.match(pathSection({ ...data, own: { model: null, place: null, problem: '' } }), /Kein Modellserver/);
  assert.doesNotMatch(modelsPage({ ...data, can_set_budget: true }), /type="password"|name="key"/);
});

test('gesperrte Modelle sind sichtbar, aber nicht wählbar, und nennen den Grund', () => {
  const section = applicationSection(data);
  assert.match(section, /<option value="\[&quot;rented&quot;,&quot;m \\&quot;Q4\\&quot;&quot;\]" selected>/);
  assert.match(section, /<option value="[^"]*mistral-5-flash[^"]*" disabled>mistral-5-flash \(Mistral, direkt\), gesperrt/);
  assert.match(section, /Gesperrte Modelle \(1\)[^]*Rechtsprüfung &lt;b&gt;offen&lt;\/b&gt;<br>Nicht gemessen/);
  assert.equal(section.match(/data-assign/g).length, 1);
  assert.throws(() => chosenModel(null), /gesperrt/);
  assert.deepEqual([chosenModel(''), chosenModel('["own","m"]')], [{ path: '', model: '' }, { path: 'own', model: 'm' }]);
  assert.match(costSection(data), /Prüfaufträge<\/td><td>Mistral, direkt<\/td><td>3<\/td><td>0,50 \$[^]*Eigener Betrieb/);
});

test('KI-Wege: nur legal sieht Formulare, eine Freigabe nennt ihr Ende', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/ki-wege'), { area: 'internal', page: 'legal', aiPaths: true });
  const path = data.paths[1], page = { paths: [path], history: [{ recorded_at: '2026-12-31T10:00:00+00:00', actor: 'lena', path: 'mistral', outcome: 'released', valid_until: '2027-03-31', reason: '<b>' }],
    names: data.names, today: '2026-12-31', longest: 183, checked: '2026-12-31', can_decide: false };
  assert.doesNotMatch(pathsPage(page), /<form/);
  assert.match(pathsPage(page), /Freigegeben bis[^]*&lt;b&gt;/);
  const open = pathCard(path, { ...page, can_decide: true });
  assert.match(open, /data-action="release"[^]*min="2027-01-01" max="2027-07-02"[^]*name="no_training" required/);
  assert.doesNotMatch(open, /data-action="revoke"/);
  assert.match(pathCard({ ...path, state: { id: 'released', label: 'Freigegeben' }, review: { valid_until: '2027-03-31', contract: 'V', retention: 'K' } }, { ...page, can_decide: true }), /data-action="revoke"[^]*verlängern/);
});

test('Messungen zeigen Kennzahlen ungeschönt und warnen bei wenigen Fällen', () => {
  const section = measurementSection(measurements);
  assert.match(section, /mindestens 95 % richtig, 99 % verwertbar[^]*Nur 13 Fälle: Das belegt wenig[^]*m &lt;b&gt;[^]*Nicht bestanden[^]*94,9 % richtig · 99,5 % verwertbar[^]*erfundene Angaben: 1 · 13 Fälle · 2 s je Fall · 0,40 \$[^]*fall &lt;1&gt;: erwartet unclear, erhalten nichts Verwertbares[^]*3 Messungen auf früherer Grundlage/);
  assert.match(section, /disabled>mistral-5-flash \(Mistral, direkt\), gesperrt[^]*Zugang &lt;fehlt&gt;/);
  assert.doesNotMatch(section, /<h4>ungemessen/);
  assert.match(measurementSection({ ...measurements, busy: true }), /disabled>Messung läuft/);
  const open = { ...newest, id: 8, result: 'interrupted', result_label: 'Unterbrochen', detail: 'Ausfall <x>', answered: 5, figures: {} };
  assert.match(measurementSection({ ...measurements, applications: [{ ...measurements.applications[0], models: [{ ...measuredModel, newest: open }] }] }), /5 von 13 Fällen beantwortet\. Ausfall &lt;x&gt;[^]*Letzte abgeschlossene Messung: Nicht bestanden/);
});

test('KI-Freigaben: nur die zuständige Rolle entscheidet, und nur über eine bestandene Messung', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/ki-freigaben'), { area: 'internal', page: 'legal', aiReleases: true });
  const [application] = measurements.applications, passed = { ...measuredModel, newest: { ...newest, result: 'passed' }, releasable: true };
  const page = (more) => releasePage({ ...measurements, applications: [{ ...application, data_class: 'Interne Angaben', release_role: 'management', can_decide: true, models: [passed], ...more }], names: data.names,
    history: [{ recorded_at: newest.recorded_at, actor: 'lena', application: 'legal-review', path: 'rented', model: 'm', outcome: 'revoked', reason: '<i>' }] });
  assert.match(page(), /data-release="[^"]*released[^"]*7[^"]*"[^]*Modell freigeben[^]*Prüfaufträge<\/td>[^]*Widerrufen<\/td><td>&lt;i&gt;/);
  assert.doesNotMatch(page({ can_decide: false }), /<form/);
  assert.match(page({ can_decide: false }), /Freigabe durch die Rolle management/);
  assert.doesNotMatch(releaseCard(application, measuredModel, true), /<form/);
  assert.match(releaseCard(application, measuredModel, true), /2 Messungen auf derselben Grundlage/);
  assert.match(releaseCard(application, { ...passed, releasable: false, state: { id: 'released', label: 'Freigegeben' } }, true), /Freigabe widerrufen/);
});

test('Läufe übernimmt nur legal, erst nach allen Urteilen, und die Folge steht dabei', () => {
  const run = { id: 4, area: 'review', recorded_at: '2026-12-31T10:00:00+00:00', cases: 50, unchecked: 45, open: 0, adopted: false };
  const page = (runs, allowed = true) => adoptionSection({ runs, areas: { review: 'Prüfen <b>' }, can_decide: allowed, adoptions: [{ recorded_at: run.recorded_at, actor: 'lena', run_id: 4, outcome: 'withdrawn', reason: '<i>' }] });
  assert.match(page([run]), /beendet alle Messungen und Freigaben[^]*Prüfen &lt;b&gt;, Lauf 4[^]*davon 45 ohne Prüfung[^]*data-adoption="4" data-adopt="true"[^]*Fälle übernehmen[^]*Zurückgezogen<\/td><td>&lt;i&gt;/);
  assert.match(page([{ ...run, adopted: true }]), /data-adopt="false"[^]*Fälle zurückziehen/);
  assert.doesNotMatch(page([{ ...run, open: 3 }]), /<form/);
  assert.doesNotMatch(page([run], false), /<form/);
});
