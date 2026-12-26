import test from 'node:test';
import assert from 'node:assert/strict';
import { developmentView, estimateView, ideaBody, simulationView } from '../webapp/internal-workspace/product-development.mjs';

const none = { cases: 0, total: '0.00', per_year: '0.00', low: '0.00', high: '0.00', few: true };
const some = { cases: 3, total: '1400.00', per_year: '14.00', low: '2.00', high: '26.00', few: true };
const features = [{ key: 'wear', label: 'Verschleiß', values: [{ code: 'yes', label: 'Ja' }, { code: 'no', label: 'Nein' }] }];
const data = { features, exclusions: [{ id: 'vehicle', text: 'Fahrzeuge' }], product: 'Demo <1>', groups: { new: 'Neu gedeckt', open: 'Offen', unaffected: 'Nicht betroffen' }, few: 30,
  states: { estimated: 'Geschätzt', constant: 'Nicht schätzbar' }, claims: [], ideas: [], simulations: [], tariffs: [], estimates: [] };
const idea = { id: 1, title: '<b>Idee', definition: { requires: { wear: ['yes'] }, limit: '1000.00', deductible: null, lifts: ['vehicle'] } };
const simulation = { idea_id: 1, sample_id: 2, product_version: 'demo-4', ruleset: 'as-if-v1', assignment_ruleset: 'z-v1', recorded_at: '2026-12-26T10:00:00+00:00',
  result: { groups: { new: some, open: none, unaffected: { ...none, cases: 7 } }, extra: some, with_open: some, missing: { Vorsatz: 2 }, cases: 10, contract_years: 100, limits: ['Nicht gemeldete Schäden fehlen.'],
    today: { coverages: [{ title: 'Sachschäden', ...some }], unclear: 4, uncovered: 5 } } };

test('ohne Daten nennt die Seite die Schritte und die Herkunft der Schäden', () => {
  const page = developmentView(data);
  assert.match(page, /Gemeldete Schäden bleiben außen vor[^]*Noch keine Schäden[^]*Noch keine Idee[^]*Demo &lt;1&gt;[^]*Noch keine Auswertung[^]*Marktpreise fehlen/);
});

test('Ideen lassen sich erst mit Schäden auswerten', () => {
  assert.match(developmentView({ ...data, ideas: [idea] }), /&lt;b&gt;Idee[^]*Verschleiß: Ja[^]*Aufgehoben: Fahrzeuge[^]*zuerst Schäden erzeugen/);
  assert.match(developmentView({ ...data, ideas: [idea], claims: [{ id: 2, cases: 10, contracts: 100, years: 1, seed: 1 }] }), /ideas\/1\/simulations/);
});

test('die Auswertung trennt offene Fälle, nennt Bandbreite, Fallzahl und Grenzen', () => {
  const html = simulationView(simulation, idea, data);
  assert.match(html, /14,00 EUR<\/strong>, Bandbreite 2,00 EUR bis 26,00 EUR[^]*wenige Fälle[^]*Kein Fall, keine Bandbreite[^]*Vorsatz \(2\)[^]*4 Schäden mit fehlenden Angaben, 5 ohne[^]*Nicht gemeldete Schäden fehlen[^]*10 erzeugte Schäden/);
});

test('die Schätzung zeigt Bandbreite, Treffer und nicht Schätzbares ohne Preis', () => {
  const html = estimateView({ sample_id: 1, ruleset: 'p-v1', recorded_at: simulation.recorded_at, profile: { age: 35 }, result: { tariffs: 48, providers: 12,
    prices: [{ titles: ['A', 'B'], state: 'estimated', price: '6.87', low: '6.00', high: '7.50', given: '6.50', found: true }, { titles: ['C'], state: 'constant', given: '18.00' }],
    replicas: { mean: 0.006, largest: 0.017, tariffs: [{ provider: 'P', tariff: 'T', mean: 0.006, largest: 0.017 }] } } }, data);
  assert.match(html, /1 von 1 vorgegebenen[^]*A \+ B[^]*6,87 EUR[^]*getroffen[^]*C<\/th><td>–<\/td>[^]*Nicht schätzbar[^]*0,6 %[^]*1,7 %/);
});

test('das Formular sendet nur gewählte Merkmale und Beträge mit Punkt', () => {
  const form = new FormData();
  for (const [key, value] of [['title', 'Idee'], ['wear', 'yes'], ['lifts', 'vehicle'], ['limit', '1000,50'], ['deductible', ' ']]) form.append(key, value);
  assert.deepEqual(ideaBody(form, [...features, { key: 'intent', values: [] }]), { title: 'Idee', lifts: ['vehicle'], limit: '1000.50', deductible: null, requires: { wear: ['yes'] } });
});
