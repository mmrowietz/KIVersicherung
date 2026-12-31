import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { applicationSection, budgetSection, chosenModel, costSection, modelsPage, pathSection, switchSection } from '../webapp/technical-workspace/ai-models.mjs';
import { pathCard, pathsPage } from '../webapp/internal-workspace/legal-ai-paths.mjs';

const data = {
  switches: [{ id: 'external', name: 'Externe <KI>', text: 'Schnittstellen', enabled: false }, { id: 'own', name: 'Eigener Modellserver', text: 'Selbst betrieben', enabled: true }],
  switch_changes: [{ switch: 'own', enabled: 1, actor: 'tina', reason: '<b>Test</b>', recorded_at: '2026-12-31T10:00:00+00:00' }],
  limit: 25, spent: 12.5, limit_changes: [], highest_limit: 1000, can_set_budget: false, checked: '2026-12-31',
  providers: [{ id: 'mistral', name: 'Mistral', address: 'api.mistral.ai', has_key: false, installed: false, access: 'MISTRAL_API_KEY', models: [{ name: 'mistral-5-flash', prices: [0.21, 0.6] }] }],
  own: { model: 'testmodell · Q4', place: 'Gemieteter Rechner', problem: '' }, paths_checked: '2026-12-31', checks: [], benchmarks: { agent: [], prediction: [] },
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
