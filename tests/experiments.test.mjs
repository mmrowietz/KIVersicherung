import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { ownClaim } from '../webapp/customer-portal/claims.mjs';
import { overviewSections } from '../webapp/customer-portal/mailbox.mjs';
import { experimentBody, experimentCard, experimentsView, kindsSection } from '../webapp/internal-workspace/experiments.mjs';
import { chosen, experience, measurementText, VARIANTS, watchForm } from '../webapp/shared/experiments.mjs';

globalThis.crypto ??= webcrypto; // Ältere Node-Versionen kennen es nur als Modul.
const MAIL = 'portal.mailbox.new_form', BUTTON = 'portal.dispute.file_button';

test('Oberfläche und Backend kennen dieselben Varianten', () => {
  const source = readFileSync(new URL('../backend/modules/experiments/elements.py', import.meta.url), 'utf8').split('VARIANTS = {')[1].split('\n}')[0];
  for (const [key, codes] of Object.entries(VARIANTS)) {
    const part = source.split(`"${key}"`)[1].split('"portal.')[0];
    assert.deepEqual([...part.matchAll(/Variant\((STANDARD|"(\w+)")/g)].map((found) => found[2] ?? 'standard'), codes);
  }
  assert.equal([...source.matchAll(/"portal\.[\w.]+": /g)].length, Object.keys(VARIANTS).length);
});

test('ohne Zuweisung, bei Fehlern und unbekannten Werten gilt der Standard und nichts wird gesendet', async () => {
  for (const answer of [{ variants: {} }, { variants: { [MAIL]: 'andere' } }, null]) {
    const calls = [];
    const place = await experience(MAIL, async (path) => { calls.push(path); if (!answer) throw new Error(); return answer; });
    place.report('view');
    assert.equal(place.variant, 'standard');
    assert.equal(calls.length, 1);
  }
  const warn = console.warn, warnings = [];
  console.warn = (text) => warnings.push(text);
  assert.deepEqual(chosen({ x: 'first' }, 'x'), { variant: 'standard', measured: false });
  console.warn = warn;
  assert.equal(warnings.length, 1);
});

test('jedes Ereignis geht je Besuch einmal hinaus und enthält keine Inhalte', async () => {
  const sent = [];
  const place = await experience(MAIL, async (path, body) => { if (body) sent.push(body); return { variants: { [MAIL]: 'first' } }; });
  const listeners = {}, form = watchForm({ addEventListener: (name, run) => { listeners[name] = run; } }, place);
  place.report('view'); place.report('view'); listeners.input(); listeners.input(); form.left();
  assert.deepEqual(sent.map(({ events }) => events[0].kind), ['view', 'start', 'abort']);
  assert.deepEqual(Object.keys(sent[0]), ['visit', 'events']);
  assert.deepEqual(sent[0].events[0], { element: MAIL, variant: 'first', kind: 'view' });
  assert.match(sent[0].visit, /^[0-9a-f]{32}$/);
  form.submitted(); form.left();
  assert.equal(sent.length, 4);
});

test('der Link zum Einspruch bleibt in jeder Variante, der Knopf kommt hinzu', () => {
  const claim = { id: '1', number: 'S-1', occurred_on: '2026-01-01', recorded_at: '2026-01-02', status_label: 'Beendet', policy_id: 'P', outcome: 'not_insured', items: [{ outcome: 'not_insured' }] };
  for (const variant of VARIANTS[BUTTON]) assert.match(ownClaim(claim, [], variant), /<a href="#\/disputes">Einspruch einlegen<\/a>/);
  assert.doesNotMatch(ownClaim(claim), /Einspruch erheben/);
  assert.match(ownClaim(claim, [], 'button'), /<a class="secondary-button"[^>]*href="#\/disputes">Einspruch erheben<\/a>/);
});

test('die Variante im Postfach ändert nur die Reihenfolge', () => {
  const [standard, first] = VARIANTS[MAIL].map(overviewSections);
  assert.ok(standard.indexOf('Neue Nachricht') > standard.indexOf('Nachrichten'));
  assert.ok(first.indexOf('Neue Nachricht') < first.indexOf('Nachrichten<'));
  assert.equal([...standard].sort().join(''), [...first].sort().join(''));
});

test('Widerspruch lässt sich einlegen und zurücknehmen', () => {
  assert.match(measurementText({ objected: false, running: 0 }), /data-objected="true"/);
  assert.match(measurementText({ objected: true, running: 0 }), /data-objected="false"/);
});

const item = { id: 1, title: '<b>Test</b>', hypothesis: 'H', element_label: 'Postfach', state: 'draft', state_label: 'Entwurf', groups: [{ code: 'standard', label: 'Unten', size: 3 }, { code: 'first', label: 'Oben', size: 4 }],
  primary_metric: 'interaction', secondary_metrics: [], usual_share: 0.1, relevant_share: 0.2, min_group: 200, days: 30, stop_rule: 'Keine', log: [], evaluation: null };
const state = { metrics: { interaction: 'Element benutzt' }, findings: { too_small: 'Zu wenige Kunden' }, can_release: false, username: 'anna', catalogue: { version: 'v', released: null }, experiments: [], elements: [], limits: {} };

test('Aktionen folgen dem Status, die Abwägung verlangt nur die Rolle legal', () => {
  const card = (changes, more) => experimentCard({ ...item, ...changes }, { ...state, ...more });
  assert.match(card({}), /&lt;b&gt;Test[^]*1\/approvals/);
  assert.doesNotMatch(card({}), /assessment/);
  assert.match(card({}, { can_release: true }), /assessment/);
  assert.doesNotMatch(card({ log: [{ kind: 'approval', actor: 'anna', recorded_at: '2026-01-01', reason: 'ok' }] }), /<form/);
  assert.match(card({ state: 'approved' }), /1\/start[^]*1\/shutdown/);
  assert.match(card({ state: 'running' }), /1\/shutdown/);
  assert.match(card({ state: 'ended', log: [{ kind: 'start', actor: 'a', recorded_at: '2026-01-01', reason: 'x', until: '2026-02-01' }] }), /1\/evaluations/);
});

test('die Auswertung nennt Gruppen, Unterschied und Bandbreite', () => {
  const group = (hits) => ({ assigned: 10, viewed: 5, hits: { interaction: hits } });
  const html = experimentCard({ ...item, state: 'ended', evaluation: { recorded_at: '2026-01-01', finding: 'too_small', needed_group: 200, rule: 'r', groups: { standard: group(1), first: group(3) },
    comparisons: [{ metric: 'interaction', primary: true, variant: 'first', difference: 0.2, low: -0.1, high: 0.5 }] } }, state);
  assert.match(html, /Zu wenige Kunden[^]*3 \(30 %\)[^]*\+20 Prozentpunkte[^]*-10 bis \+50/);
});

test('ohne Freigabe der Schutzstufen gibt es kein Formular', () => {
  assert.doesNotMatch(experimentsView(state), /<form/);
  assert.match(experimentsView({ ...state, can_release: true }), /elements\/release/);
});

test('die Hauptkennzahl steht nicht zugleich in den Nebenkennzahlen', () => {
  const form = new FormData();
  for (const [name, value] of [['primary_metric', 'a'], ['secondary_metrics', 'a'], ['secondary_metrics', 'b'], ['days', '30']]) form.append(name, value);
  const body = experimentBody(form);
  assert.deepEqual([body.secondary_metrics, body.days], [['b'], 30]);
});

test('Testarten: Freigabe, Rücknahme und Formular nur mit der Rolle legal', () => {
  const state = { kinds: [{ id: 1, title: 'Postfach', state: 'draft', elements: ['a'], max_days: 30, metrics: ['interaction'], abort_points: 10, stop_rule: 'Beschwerden', log: [{ kind: 'approval', actor: 'anna' }] }],
    metrics: { interaction: 'Element benutzt' }, elements: [{ key: 'a', stage: 'open', label: '<Formular>' }, { key: 'b', stage: 'rights', label: 'Einspruch' }],
    limits: { shortest_days: 7, longest_days: 365 }, can_release: true, username: 'berta', catalogue: { released: {} } };
  const html = kindsSection(state);
  assert.match(html, /kinds\/1\/approvals/);
  assert.match(html, /kinds\/1\/revocation/);
  assert.match(html, /&lt;Formular&gt;/);
  assert.doesNotMatch(html, /value="b"/);
  assert.doesNotMatch(kindsSection({ ...state, can_release: false }), /data-kind/);
  assert.doesNotMatch(kindsSection({ ...state, username: 'anna' }), /kinds\/1\/approvals/);
});
