import test from 'node:test';
import assert from 'node:assert/strict';
import { eventHref, parseRoute } from '../webapp/navigation.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { catalogPage, eventCards, eventPage, processEvents } from '../webapp/technical-workspace/business-events.mjs';
import { eventSteps, pathDiagram, pathTable } from '../webapp/technical-workspace/event-paths.mjs';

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

test('Pfade eines Übergangs stehen zusammen, unveränderte Zustände führen zu einem gemeinsamen Ende', () => {
  const steps = eventSteps([end, keep], 'contract');
  assert.deepEqual(steps.map((step) => [step.event.code, step.from, step.to]),
    [['end_it', ['active', 'expiring'], 'ended'], ['keep', ['active', 'expiring'], '']]);
  assert.equal(eventSteps([event('k', 'K', 'change', [keep.paths[0]])], 'contract')[0].to, 'active');
});

test('Grafik verbindet jeden Startzustand über den Vorgang mit dem Endzustand', () => {
  const svg = pathDiagram(contract, eventSteps([end, keep], 'contract'));
  assert.equal(svg.match(/class="path-line"/g).length, 6);
  assert.equal(svg.match(/marker-end=/g).length, 2);
  assert.match(svg, /href="#\/processes\/vorgaenge\/end_it"/);
  assert.match(svg, /Kündigung &amp; Ende: Aktiv, Läuft aus → Beendet &lt;x&gt;/);
  assert.match(svg, /Zustand bleibt/);
  assert.doesNotMatch(svg, /undefined|NaN|<x>/);
});

test('Tabelle nennt jeden Pfad mit Bedingung und Schlüssel', () => {
  const html = pathTable(contract, [end, keep]);
  assert.equal(html.match(/<tr>/g).length, 5);
  assert.match(html, /contract.active<wbr>&gt;end_it<wbr>&gt;contract.ended/);
  assert.match(html, /Aktiv <small>\(bleibt\)<\/small><\/td><td>läuft noch/);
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
