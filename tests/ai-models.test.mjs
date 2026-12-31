import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { budgetSection, modelsPage, ownSection, providerSection, switchSection } from '../webapp/technical-workspace/ai-models.mjs';

const data = {
  switches: [{ id: 'external', name: 'Externe <KI>', text: 'Schnittstellen', enabled: false }, { id: 'own', name: 'Eigener Modellserver', text: 'Selbst betrieben', enabled: true }],
  switch_changes: [{ switch: 'own', enabled: 1, actor: 'tina', reason: '<b>Test</b>', recorded_at: '2026-12-31T10:00:00+00:00' }],
  limit: 25, spent: 12.5, limit_changes: [], highest_limit: 1000, can_set_budget: false, checked: '2026-12-31',
  providers: [{ id: 'mistral', name: 'Mistral', address: 'api.mistral.ai', has_key: false, installed: false, access: 'MISTRAL_API_KEY', models: [{ name: 'mistral-5-flash', prices: [0.21, 0.6] }] }],
  own: { model: 'testmodell · Q4', place: 'Gemieteter Rechner', problem: '' },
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
  assert.match(providerSection(data), /Zugang fehlt \(<code>MISTRAL_API_KEY<\/code>\)<br>Paket fehlt[^]*0,21 \/ 0,60/);
  assert.match(ownSection(data), /testmodell · Q4 \(Gemieteter Rechner\)/);
  assert.match(ownSection({ own: { model: null, place: null, problem: '' } }), /Kein Modellserver/);
  assert.doesNotMatch(modelsPage({ ...data, can_set_budget: true }), /type="password"|name="key"/);
});
