import test from 'node:test';
import assert from 'node:assert/strict';
import { privacyForms } from '../webapp/privacy.mjs';
import { runCard } from '../webapp/admin/erasure-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const overview = { ruleset: 'r1', running: [], requests: [], measures: [],
  deadlines: [{ kind: 'contract', policy_id: 'P1', erasable_from: '2037-01-01', blocked: null, erased: false }] };
const item = { kind: 'contract', policy_id: 'P1', customer_id: 'K1', erasable_from: '2026-01-01', outcome: null };
const run = { id: 3, recorded_at: '2026-12-24T10:00:00+00:00', recorded_by: 'chefin', decision: null, items: [item] };

test('Fristen und Aktionen richten sich nach laufenden Verträgen', () => {
  const free = privacyForms(overview);
  assert.match(free, /Vertrag P1: löschbar ab 2037-01-01/);
  assert.match(free, /Verarbeitung einschränken/);
  const running = privacyForms({ ...overview, running: ['P1'] });
  assert.match(running, /gespeichert und abgelehnt/);
  assert.doesNotMatch(running, /Verarbeitung einschränken/);
});

test('Geltende Maßnahmen lassen sich aufheben, Texte sind maskiert', () => {
  const html = privacyForms({ ...overview, measures: [
    { kind: 'hold', reason: '<b>Streit</b>', recorded_by: 'x', recorded_at: '2026-12-24T10:00:00+00:00', lifted_at: null }] });
  assert.match(html, /Löschsperre aufheben/);
  assert.doesNotMatch(html, /Löschsperre setzen|<b>Streit/);
});

test('Nur die neueste offene Vorschau ist freigebbar', () => {
  assert.match(runCard(run, true), /Freigeben und löschen/);
  assert.match(runCard(run, true), /name="confirm" required/);
  assert.doesNotMatch(runCard(run, false), /<form/);
  assert.doesNotMatch(runCard({ ...run, items: [] }, true), /Freigeben/);
});

test('Ein abgebrochener Lauf lässt sich fortsetzen, ein fertiger nicht', () => {
  const decision = { outcome: 'approved', recorded_by: 'chefin' };
  assert.match(runCard({ ...run, decision }, false), /Offene Einträge löschen/);
  const done = runCard({ ...run, decision, items: [{ ...item, outcome: 'skipped', reason: 'Löschsperre' }] }, true);
  assert.match(done, /übersprungen: Löschsperre/);
  assert.doesNotMatch(done, /<form/);
});

test('Löschläufe liegen in der Verwaltung', () => {
  assert.deepEqual(areaLocation('/verwaltung', '#/erasure'), { area: 'admin', page: 'erasure' });
  assert.equal(areaLocation('/verwaltung', '#/x').page, 'not-found');
});
