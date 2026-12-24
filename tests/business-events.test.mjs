import test from 'node:test';
import assert from 'node:assert/strict';
import { eventHref, parseRoute, stateHref } from '../webapp/navigation.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { catalogPage, eventCards, eventPage, processEvents, statePage } from '../webapp/technical-workspace/business-events.mjs';
import { eventSteps, lineActive, outcomeLabel, pathDiagram, pathTable, wrap } from '../webapp/technical-workspace/event-paths.mjs';

const path = (code, from, to, step = 0, more = {}) => ({ key: `contract.${from}>${code}>contract.${to}`, subject: 'contract', from, to, step,
  unchanged: false, condition: '', ...more });
const event = (code, label, category, paths) => ({ code, label, category, initiator: 'customer', state: 'implemented', effective_rule: 'Ab heute',
  notice_days: null, preconditions: [], consequences: [{ code: 'x', description: 'Folge <1>', after_end: true }], triggers: ['Tageslauf'], processes: [{ id: 'renewal', title: 'Verlängerung' }], executed_by: 'catalog', paths });
const contract = { code: 'contract', label: 'Vertrag', note: 'Hinweis', states: [
  { code: 'active', label: 'Aktiv', description: 'läuft' }, { code: 'expiring', label: 'Läuft aus', description: 'endet' },
  { code: 'ended', label: 'Beendet <x>', description: 'vorbei' }] };
const unused = { code: 'mandate', label: 'Mandat', note: '', states: [{ code: 'none', label: 'Keins', description: '' }] };
const end = event('end_it', 'Kündigung & Ende', 'termination', [path('end_it', 'active', 'ended'), path('end_it', 'expiring', 'ended')]);
const keep = event('keep', 'Neuer Tarif', 'change', [path('keep', 'active', 'active', 0, { unchanged: true, condition: 'läuft noch' }),
  path('keep', 'expiring', 'expiring', 0, { unchanged: true, condition: 'läuft noch' })]);
const login = { ...event('login', 'Anmeldung', 'account', [{ ...path('login', 'none', 'active'), subject: 'session' }]), executed_by: 'process',
  processes: [], consequences: [{ code: null, description: 'Sitzung anlegen.' }] };
const report = { ...event('report', 'Bericht', 'compliance', [{ ...path('report', 'none', 'draft'), subject: 'report' }]), state: 'planned', triggers: [], processes: [] };
const session = { code: 'session', label: 'Sitzung', note: '', states: [
  { code: 'none', label: 'Keine Sitzung', description: '' }, { code: 'active', label: 'Angemeldet', description: '' }] };
const reports = { code: 'report', label: 'Aufsichtsbericht', note: '', states: [
  { code: 'none', label: 'Kein Bericht', description: '' }, { code: 'draft', label: 'Entwurf', description: '' }] };
const data = { subjects: [contract, unused, session, reports], processes: { renewal: ['keep', 'login', 'fehlt'] },
  general: { version: 'g1', events: [login, report] }, catalogs: [
  { line: 'Haftpflicht', product: 'Demo', versions: ['1', '2'], catalog: { version: 'v1', events: [end, keep] } }] };

test('Vorgänge haben eigene Adressen unter den Prozessen', () => {
  assert.deepEqual(parseRoute(eventHref()), { page: 'events' });
  assert.deepEqual(parseRoute(eventHref('end_it')), { page: 'event', id: 'end_it' });
  assert.equal(areaLocation('/technik', eventHref('end_it')).page, 'event');
  assert.equal(areaLocation('/intern', eventHref()).page, 'not-found');
  assert.equal(areaLocation('/', eventHref()).redirect, '/technik#/processes/vorgaenge');
});

const review = event('review', 'Klärung', 'application', [path('review', 'active', 'expiring', 0, { condition: 'Regeln erfüllt' }),
  path('review', 'active', 'ended', 1, { condition: 'Regeln nicht erfüllt' }), path('review', 'expiring', 'ended', 2)]);

test('Ein Vorgang ist ein Schritt mit mehreren Ausgängen, unveränderte Zustände führen zu einem gemeinsamen Ende', () => {
  const steps = eventSteps([end, keep, review, login], 'contract');
  assert.deepEqual(steps.map((step) => [step.event.code, step.from, step.outcomes.map((item) => [item.from, item.to, item.condition])]), [
    ['end_it', ['active', 'expiring'], [[['active', 'expiring'], 'ended', '']]],
    ['keep', ['active', 'expiring'], [[['active', 'expiring'], '', 'läuft noch']]],
    ['review', ['active', 'expiring'], [[['active'], 'expiring', 'Regeln erfüllt'], [['active'], 'ended', 'Regeln nicht erfüllt'], [['expiring'], 'ended', '']]]]);
  assert.equal(eventSteps([event('k', 'K', 'change', [keep.paths[0]])], 'contract')[0].outcomes[0].to, 'active');
});

test('Grafik zeigt je Vorgang eine Kachel und die Ausgänge an den Verbindern', () => {
  const svg = pathDiagram(contract, eventSteps([end, keep, review], 'contract'));
  assert.equal(svg.match(/class="path-step"/g).length, 3);
  assert.equal(svg.match(/marker-end=/g).length, 5);
  assert.equal(svg.match(/class="path-line"/g).length, 11);
  const outcomes = [...svg.matchAll(/<text class="path-outcome"[^>]*data-to="(\w*)"[^>]*>(.*?)<\/text>/g)].map(([, to, text]) => [to, text.replace(/<[^>]+>/g, '')]);
  assert.deepEqual(outcomes, [['expiring', 'Regeln erfüllt'], ['ended', 'Regeln nicht erfüllt'], ['ended', 'Aus „Läuft aus“'], ['', 'läuft noch']]);
  for (const [tile] of svg.matchAll(/<a [^]*?<\/a>/g)) assert.doesNotMatch(tile.replace(/<title>[^]*?<\/title>|aria-label="[^"]*"/g, ''), /Regeln|läuft noch/);
  assert.match(svg, /href="#\/processes\/vorgaenge\/end_it"/);
  assert.match(svg, /Kündigung &amp; Ende: Aktiv, Läuft aus → Beendet &lt;x&gt;/);
  assert.match(svg, /Zustand bleibt/);
  assert.doesNotMatch(svg, /undefined|NaN|<x>/);
});

test('Texte an Verbindern bleiben vollständig und brechen um', () => {
  const [step] = eventSteps([review], 'contract');
  assert.equal(outcomeLabel(step, step.outcomes[0], () => 'x'), 'Regeln erfüllt');
  assert.equal(outcomeLabel({ from: ['a'] }, { from: ['a'], condition: '' }, () => 'x'), '');
  assert.deepEqual(wrap('eins zwei drei', 9), ['eins zwei', 'drei']);
  assert.deepEqual(wrap('', 9), []);
});

test('Hervorhebung folgt nur möglichen Pfaden', () => {
  const lines = [{ step: '0', from: 'active' }, { step: '0', from: 'expiring' }, { step: '0', outcome: '0', from: 'active', to: 'expiring' },
    { step: '0', outcome: '1', from: 'active expiring', to: 'ended' }, { step: '1', from: 'active' }];
  const active = (picked) => lines.flatMap((line, i) => (lineActive(line, picked, lines) ? [i] : []));
  assert.deepEqual(active({ step: '0' }), [0, 1, 2, 3]);
  assert.deepEqual(active(lines[2]), [0, 2]);
  assert.deepEqual(active({ state: 'from:expiring' }), [1, 3]);
  assert.deepEqual(active({ state: 'to:expiring' }), [0, 2]);
});

test('Tabelle nennt jeden Pfad mit Bedingung und Schlüssel', () => {
  const html = pathTable(contract, [end, keep]);
  assert.equal(html.match(/<tr>/g).length, 5);
  assert.match(html, /contract.active<wbr>&gt;end_it<wbr>&gt;contract.ended/);
  assert.match(html, /Aktiv<\/a> <small>\(bleibt\)<\/small><\/td><td>läuft noch/);
});

test('Katalog zeigt nur betroffene Gegenstände und unterscheidet Produktversionen', () => {
  const html = catalogPage(data);
  assert.match(html, /v1 · g1[^]*4 Vorgänge[^]*2 davon laufen in allen Sparten[^]*gelten für Haftpflicht, Demo \(1, 2\)[^]*gegenstand-contract[^]*gegenstand-session/);
  assert.doesNotMatch(html, /gegenstand-mandate|event-catalog|undefined/);
  const two = { ...data, catalogs: [...data.catalogs, { ...data.catalogs[0], versions: ['3'], catalog: { version: 'v2', events: [end] } }] };
  assert.match(catalogPage(two, 1), /<option value="1" selected>Haftpflicht, Demo \(3\)/);
  assert.equal(eventPage(two, 'end_it').match(/<h2>Ablauf<\/h2>/g).length, 2);
});

test('Übersicht und Einzelansicht beschreiben den Vorgang', () => {
  assert.match(eventCards(data), /Änderung am Vertrag[^]*Neuer Tarif[^]*Beendigung[^]*Kündigung &amp; Ende[^]*2 Pfade/);
  const html = eventPage(data, 'end_it');
  for (const text of ['Kunde', 'Ab heute', 'Folge &lt;1&gt;', 'auch nach Vertragsende', 'contract.ended']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /undefined|Neuer Tarif/);
  assert.equal(eventPage(data, 'fehlt'), null);
});

test('Jeder Zustand ist aus Grafik, Tabelle und Zustandsliste erreichbar', () => {
  assert.equal(stateHref('contract', 'active'), '#/processes/vorgaenge/zustand/contract.active');
  assert.deepEqual(parseRoute(stateHref('contract', 'ended_death')), { page: 'event-state', id: 'contract.ended_death' });
  assert.equal(parseRoute('#/processes/vorgaenge/zustand/contract').page, 'not-found');
  assert.equal(areaLocation('/technik', stateHref('contract', 'active')).page, 'event-state');
  assert.equal(areaLocation('/intern', stateHref('contract', 'active')).page, 'not-found');
  assert.equal(areaLocation('/', stateHref('contract', 'active')).redirect, '/technik#/processes/vorgaenge/zustand/contract.active');
  const svg = pathDiagram(contract, eventSteps([end, keep], 'contract'));
  assert.match(svg, /<a href="#\/processes\/vorgaenge\/zustand\/contract\.active" aria-label="Startzustand Aktiv" class="path-state"/);
  assert.match(svg, /aria-label="Endzustand Beendet &lt;x&gt;" class="path-state"/);
  assert.match(svg, /<g class="path-state same"[^]*Zustand bleibt[^]*<\/g>/);
  assert.equal(pathTable(contract, [end]).match(/zustand\/contract/g).length, 4);
  assert.match(catalogPage(data), /<dt><a href="#\/processes\/vorgaenge\/zustand\/contract\.active">Aktiv/);
});

test('Zustandsseite trennt Vorgänge nach Richtung und nennt alle verbundenen Prozesse', () => {
  const loose = { ...review, processes: [] };
  const own = { ...data, catalogs: [{ ...data.catalogs[0], catalog: { version: 'v1', events: [end, keep, loose] } }] };
  const html = statePage(own, 'contract.expiring');
  const [, comes, goes, stays, processes] = html.split('<section class="detail-panel">');
  assert.match(comes, /So entsteht der Zustand[^]*Klärung: Aktiv → Läuft aus \(Regeln erfüllt\)/);
  assert.doesNotMatch(comes, /Kündigung|nicht erfüllt/);
  assert.match(goes, /So geht es weiter[^]*Kündigung &amp; Ende: Läuft aus → Beendet/);
  assert.match(goes, /Klärung: Läuft aus → Beendet/);
  assert.match(stays, /ohne Zustandswechsel[^]*Neuer Tarif/);
  assert.match(processes, /Verbundene Prozesse[^]*#\/processes\/renewal">Verlängerung[^]*Führt weiter[^]*Kündigung &amp; Ende[^]*Zustand bleibt[^]*Neuer Tarif[^]*Ohne eigene Prozessansicht[^]*Führt hierher[^]*Klärung<\/a> <small>\(Tageslauf\)/);
  assert.match(html, /zustand\/contract\.expiring" aria-current="page">Läuft aus/);
  const markers = [...html.matchAll(/<marker id="([^"]+)"/g)].map((match) => match[1]);
  assert.equal(new Set(markers).size, 3);
  assert.doesNotMatch(html, /undefined|null|NaN/);
  assert.match(statePage(own, 'contract.ended'), /Kein Vorgang führt aus diesem Zustand heraus/);
  assert.match(statePage(own, 'contract.active'), /Kein Vorgang führt in diesen Zustand/);
  assert.match(statePage(own, 'mandate.none'), /Kein Vorgang berührt diesen Zustand/);
  for (const id of ['contract.fehlt', 'fehlt.active']) assert.equal(statePage(own, id), null);
});

test('Zustandsseite fasst Produktversionen mit gleichen Pfaden zusammen', () => {
  const [first] = data.catalogs, second = { ...first, versions: ['3'], catalog: { version: 'v2', events: [end] } };
  const count = (html) => html.match(/<h2>Verbundene Prozesse/g).length;
  assert.equal(count(statePage({ ...data, catalogs: [first, second] }, 'contract.ended')), 1);
  const html = statePage({ ...data, catalogs: [first, second] }, 'contract.active');
  assert.equal(count(html), 2);
  assert.match(html, /<h2>Haftpflicht, Demo \(3\)<\/h2>/);
});

test('Übergreifende und geplante Vorgänge sind als solche erkennbar', () => {
  assert.match(eventCards(data), /4 Vorgänge[^]*Konten und Anmeldung[^]*Anmeldung[^]*Recht und Aufsicht[^]*Bericht <span class="event-planned">Geplant/);
  const html = eventPage(data, 'login');
  assert.match(html, /Alle Sparten und Produkte[^]*Ausgelöst über<\/dt><dd>Tageslauf[^]*Der Ablauf führt die Folgen selbst aus/);
  assert.doesNotMatch(html, /undefined|null|<dt>Prozess/);
  assert.match(eventPage(data, 'report'), /Noch nicht auslösbar[^]*Noch nicht umgesetzt[^]*path-step planned[^]*\(geplant\)/);
  assert.match(eventPage(data, 'keep'), /<dt>Prozess<\/dt><dd><a href="#\/processes\/renewal">Verlängerung[^]*/);
});

test('Ein Prozess zeigt seine Vorgänge', () => {
  const html = processEvents(data, 'renewal');
  assert.match(html, /Vorgänge in diesem Prozess[^]*Neuer Tarif[^]*Anmeldung/);
  assert.equal(html.match(/class="process-card"/g).length, 2);
  assert.equal(processEvents(data, 'unbekannt'), '');
});
