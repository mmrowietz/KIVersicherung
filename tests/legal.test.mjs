import test from 'node:test';
import assert from 'node:assert/strict';
import { actPage, legalHref, overviewPage, provisionList, provisionPage, validity, wordingText } from '../webapp/internal-workspace/legal.mjs';
import { evidenceFields, headnoteList, interpretationsPage, proposalBody, threadCard } from '../webapp/internal-workspace/legal-interpretations.mjs';
import { agentPage, agentPanel, authorText, predictionPage } from '../webapp/internal-workspace/legal-agent.mjs';
import { benchmarkSection, checkSection } from '../webapp/shared/model-measurements.mjs';
import { automationPanel, terminationPanel, findingBody, findingCard, quoteFields, reviewPage, reviewsPage, subjectOptions } from '../webapp/internal-workspace/legal-reviews.mjs';
import { changeList, outageSection, statusSection, updateOverview } from '../webapp/internal-workspace/legal-updates.mjs';
import { decisionCard, decisionHref, decisionList, decisionOverview, decisionPage } from '../webapp/internal-workspace/legal-decisions.mjs';
import { adoptionsPage, classificationBody, classificationSection, positionCard, positionHref, positionList, positionOverview, positionPage } from '../webapp/internal-workspace/legal-positions.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const base = { id: 'muster', abbreviation: 'MusterG <b>', name: 'Mustergesetz', jurisdiction: 'DE', note: '', url: 'https://example.invalid/',
  binding: { code: 'direct', label: 'Unmittelbar geltend', meaning: 'Gesetz' }, failure: null };
const version = (id, state, valid_from, more = {}) => ({ id, state, valid_from, valid_from_basis: 'source', recorded_at: '2026-12-24T10:00:00+00:00',
  status: '', title: 'Titel', provisions: 2, changes: null, ...more });

test('Rechtsdatenbank ist nur intern erreichbar, auch mit Rechtsakt, Stand und Vorschrift', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/vvg/p28'), { area: 'internal', page: 'legal', act: 'vvg', on: undefined, key: 'p28' });
  assert.equal(areaLocation('/intern', '#/legal/idd/stand/2027-01-30').on, '2027-01-30');
  assert.equal(areaLocation('/intern', legalHref()).page, 'legal');
  assert.equal(areaLocation('/', '#/legal/vvg').redirect, '/intern#/legal/vvg');
  for (const area of ['/technik', '/kundenportal']) assert.equal(areaLocation(area, '#/legal').page, 'not-found');
  assert.equal(areaLocation('/intern', '#/legal/vvg/../x').page, 'not-found');
});

test('Übersicht trennt Rechtsräume und zeigt fehlende und gescheiterte Abrufe', () => {
  const acts = [{ ...base, current: version(1, 'current', '2026-01-01', { valid_from_basis: 'observed' }), future: 1, succeeded_at: '2026-12-24T10:00:00+00:00',
    failure: { recorded_at: '2026-12-25T10:00:00+00:00', detail: 'x' } }, { ...base, id: 'eu-akt', jurisdiction: 'EU', current: null, future: 0, succeeded_at: null }];
  const html = overviewPage({ acts, sources: [{ name: 'Quelle', coverage: 'Alles', terms: 'Frei.', gaps: 'Keine' }] });
  assert.match(html, /Deutsches Recht[^]*MusterG &lt;b&gt;[^]*erfasst am 2026-01-01[^]*1 künftige Fassung[^]*gescheitert am 2026-12-25[^]*Europäischen Union[^]*Noch nicht abgerufen/);
  assert.match(html, /nicht juristisch geprüft/);
  assert.doesNotMatch(html, /Bestand ist leer/);
  assert.match(overviewPage({ acts: [acts[1]], sources: [] }), /Bestand ist leer/);
});

test('Rechtsakt nennt Änderungen je Fassung und verlinkt andere Stände', () => {
  const current = version(1, 'current', '2025-01-01');
  const act = { ...base, version: current, provisions: [{ key: 'p1', label: '§ 1', title: 'Zweck' }, { key: 'p2', label: '§ 2', title: 'Frist' }],
    versions: [version(3, 'future', '2027-01-30', { changes: { added: 1, changed: 2, removed: 0 } }), current] };
  const html = actPage(act);
  assert.match(html, /#\/legal\/muster\/stand\/2027-01-30">ab 2027-01-30[^]*Künftig[^]*1 neu, 2 geändert[^]*Erste gespeicherte Fassung/);
  assert.match(html, /Vorschriften, Fassung vom 2025-01-01/);
  assert.match(provisionList(act, 'frist'), /1 Vorschrift<[^]*#\/legal\/muster\/p2/);
  assert.match(actPage({ ...act, version: null, provisions: [] }), /keine Fassung gespeichert/);
  assert.match(actPage({ ...act, version: null, versions: [], provisions: [] }), /noch nicht abgerufen/);
});

test('Vorschrift zeigt jeden Wortlaut und markiert geänderte Absätze', () => {
  assert.equal(wordingText('a\n<b>', 'a'), '<p>a</p><p><mark>&lt;b&gt;</mark></p>');
  assert.doesNotMatch(wordingText('a'), /mark/);
  const wording = (id, text, versions) => ({ id, label: id ? '§ 1' : '', title: id ? 'Zweck' : '', text, note: '', versions });
  const html = provisionPage({ ...base, key: 'p1', wordings: [wording(null, '', [version(3, 'future', '2028-01-01')]),
    wording(2, 'Neu', [version(2, 'current', '2026-01-01')]), wording(1, 'Alt', [version(1, 'past', '2025-01-01')])] });
  assert.match(html, /<h1>§ 1 MusterG &lt;b&gt;<\/h1>[^]*Künftig[^]*nicht enthalten[^]*Geltend[^]*<mark>Neu<\/mark>[^]*Früher[^]*<p>Alt<\/p>/);
  assert.equal(validity(version(1, 'past', '2025-01-01')), 'Fassung vom 2025-01-01');
});

const decision = { id: 'KORE1', court: 'BGH', panel: '4. Zivilsenat', kind: 'Urteil', decided_on: '2026-11-11', file_numbers: 'IV ZR 1/26', ecli: 'ECLI:X', url: 'https://example.invalid/',
  title: 'Titel <b>', lead: '', recorded_at: '2026-12-24T10:00:00+00:00', withdrawn_at: null };

test('Entscheidungen haben eigene Adressen', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/entscheidungen'), { area: 'internal', page: 'legal', decisions: true, id: undefined });
  assert.equal(areaLocation('/intern', decisionHref('KORE1')).id, 'KORE1');
  assert.equal(areaLocation('/technik', '#/legal/entscheidungen').page, 'not-found');
});

test('Liste nennt Fundstellen, Zweifel und blättert', () => {
  const card = decisionCard({ ...decision, given: true, places: Array.from({ length: 10 }, (_, i) => `Rn. ${i + 1}`), unclear: ['Zitiert eine frühere Fassung.'] });
  assert.match(card, /entscheidungen\/KORE1">BGH Urteil vom 2026-11-11 · IV ZR 1\/26[^]*Titel &lt;b&gt;[^]*Als Norm der Entscheidung angegeben · Zitiert in Rn. 1[^]*und 2 weiteren Stellen[^]*Unklar[^]*frühere Fassung/);
  const list = decisionList({ decisions: [decision], total: 60, page: 3, size: 25 }, 'leer');
  assert.match(list, /60 Entscheidungen[^]*data-page="2">[^]*Seite 3 von 3[^]*data-page="4" disabled/);
  assert.equal(decisionList({ decisions: [], total: 0, page: 1, size: 25 }, 'leer'), '<p>leer</p>');
  assert.doesNotMatch(decisionList({ decisions: [decision], total: 1, page: 1, size: 25 }, ''), /db-pagination/);
});

test('Entscheidung zeigt Randnummern, verlinkt sichere Vorschriften und kennzeichnet unklare', () => {
  const entry = (more) => ({ act: 'vvg', key: 'p28', name: '§ 28 VVG', given: false, unclear: '', known: true, labels: [], ...more });
  const passages = [{ section: 'Titelzeile', number: '', text: 'x' }, { section: 'Tenor', number: '', text: 'Abgewiesen.' }, { section: 'Gründe', number: '1', text: 'a\n<b>' }];
  const html = decisionPage({ ...decision, passages, citations: [entry({ given: true }), entry({ name: '§ 5a VVG', known: false, unclear: 'Alt.' }), entry({ name: '§ 999 VVG', known: false })] });
  assert.match(html, /<a href="#\/legal\/vvg\/p28">§ 28 VVG \(Norm der Entscheidung\)<\/a>[^]*§ 5a VVG[^]*Unklar[^]*Alt\.[^]*§ 999 VVG[^]*nicht im Bestand/);
  assert.match(html, /<h2>Tenor<\/h2>[^]*<h2>Gründe<\/h2>[^]*id="rn-1"[^]*<p>a<\/p><p>&lt;b&gt;<\/p>/);
  assert.match(decisionPage({ ...decision, passages: [], citations: [] }), /keinen Text auf Deutsch/);
  const gone = decisionPage({ ...decision, withdrawn_at: '2026-12-25T10:00:00+00:00', passages: [], citations: [entry()] });
  assert.match(gone, /zurückgezogen[^]*2026-12-25/);
  assert.doesNotMatch(gone, /Genannte Vorschriften/);
});

test('Übersicht der Rechtsprechung zeigt Bestand und gescheiterte Läufe', () => {
  const last = { recorded_at: '2026-12-24T10:00:00+00:00', result: 'failed', detail: 'Zeit <x>' };
  assert.match(decisionOverview({ courts: [{ court: 'BGH', count: 3 }], runs: [{ source: 'Bund', last }, { source: 'EU', last: null }] }), /BGH: 3[^]*2026-12-24 gescheitert\. Zeit &lt;x&gt;/);
  assert.match(decisionOverview({ courts: [], runs: [] }), /Noch keine Entscheidungen/);
});

test('Übersicht fasst Oberlandes- und Landgerichte zusammen', () => {
  const courts = [{ court: 'BGH', count: 3 }, { court: 'OLG Köln', count: 4 }, { court: 'OLG Hamm', count: 5 }, { court: 'LG Bonn', count: 1 }];
  assert.match(decisionOverview({ courts, runs: [] }), /<p>Oberlandesgerichte \(2\): 9 · BGH: 3 · Landgerichte \(1\): 1<\/p>/);
});

test('Entscheidung ohne deutschen Text nennt ihre Sprache', () => {
  const html = decisionPage({ ...decision, language: 'fr', passages: [{ section: 'Tenor', number: '', text: 'Non.' }], citations: [] });
  assert.match(html, /keinen deutschen Text[^]*Französisch[^]*lang="fr"/);
});

const position = { id: 'eiopa-muster', source: 'EIOPA', publisher: 'Behörde', kind: 'Leitlinie', title: 'Muster <b>', reference: 'EIOPA-BoS-14-253', published_on: '2026-01-02',
  applicable_from: '2027-01-30', language: 'en', state: 'future', state_label: 'Künftig anzuwenden', binding: { label: 'Einhalten oder begründen', meaning: 'Bedeutung' },
  source_url: 'https://example.invalid/a', document_url: 'javascript:alert(1)', recorded_at: '2026-12-24T10:00:00+00:00', adoption: null, classification: null, recheck: [], version_id: 7,
  summary: '', passages: [], versions: [{ id: 7 }], citations: [], history: [], delisted: false };
const choices = { adoption: { open: 'Offen' }, relation: { open: 'Offen' }, stance: { follow: 'Umsetzen', watch: 'Beobachten' } };
const scopes = { line: { label: 'Sparten', items: { phv: 'Haftpflicht' } } };
const made = { id: 3, version_id: 7, adoption: { id: 'open', label: 'Offen' }, relation: { id: 'open', label: 'Offen' }, stance: { id: 'watch', label: 'Beobachten' },
  scopes: { line: ['phv'] }, reasoning: 'Weil <i>', actor: 'anna', recorded_at: '2026-12-24T10:00:00+00:00', released_by: null, released_at: null };

test('Aufsicht ist intern erreichbar und trennt Status, Haltung und Prüfanlass', () => {
  assert.deepEqual(areaLocation('/intern', positionHref('eiopa-muster')), { area: 'internal', page: 'legal', positions: true, id: 'eiopa-muster' });
  assert.equal(areaLocation('/intern', positionHref()).positions, true);
  assert.equal(areaLocation('/technik', positionHref()).page, 'not-found');
  assert.match(positionCard(position), /Muster &lt;b&gt;[^]*Künftig anzuwenden[^]*ab 2027-01-30[^]*Einordnung: fehlt/);
  assert.match(positionCard({ ...position, classification: made, recheck: ['Neue Fassung.'], places: ['Rn. 1'] }), /Rn\. 1[^]*Beobachten, Entwurf[^]*Erneut prüfen[^]*Neue Fassung/);
  assert.match(positionList({ positions: [], total: 0, page: 1, size: 25 }, 'Nichts.'), /Nichts/);
  assert.match(positionOverview({ counts: [{ source: 'BaFin', kind: 'Rundschreiben', count: 8 }], runs: [] }), /BaFin: Rundschreiben 8/);
});

test('Position zeigt vollständige Quellenangabe, Erklärung der BaFin und Wortlaut getrennt von der Einordnung', () => {
  const data = { position: { ...position, adoption: { statement: 'compliant', note: 'Hinweis', table_date: '2026-11-18', url: 'https://example.invalid/t' }, delisted: true, listed_at: '2026-12-01T10:00:00+00:00',
    passages: [{ section: 'Guideline 1', number: '5', text: 'Text' }] }, choices, scopes, can_release: false };
  const html = positionPage(data);
  assert.match(html, /© Behörde, <a href="https:\/\/example\.invalid\/a"[^]*nicht mehr[^]*compliant[^]*Hinweis[^]*2026-11-18[^]*Eigene Einordnung[^]*Wortlaut[^]*lang="en"[^]*id="rn-5"/);
  assert.doesNotMatch(html, /javascript:/);
  assert.match(positionPage({ ...data, position }), /Der Wortlaut ist nicht gespeichert/);
  assert.match(adoptionsPage({ adoptions: [{ reference: 'E', title: 'T', published_on: '', applicable_from: '', statement: 'compliant', note: '', table_date: '2026-11-18', source_url: 'https://example.invalid/t' }] }), /Stand 2026-11-18/);
});

test('Einordnung bleibt gekennzeichnet, nur die Rolle legal sieht die Freigabe', () => {
  const show = (more, canRelease) => classificationSection({ position: { ...position, history: [{ ...made, ...more }, made] }, choices, scopes, can_release: canRelease });
  assert.match(show({}, true), /Haftpflicht[^]*Weil &lt;i&gt;[^]*Nicht juristisch geprüft[^]*data-release="3"[^]*Frühere Einordnungen \(1\)/);
  assert.doesNotMatch(show({}, false), /data-release/);
  assert.doesNotMatch(show({ version_id: 6 }, true), /data-release/);
  assert.match(show({ released_by: 'bernd', released_at: '2026-12-25T10:00:00+00:00' }, true), /Freigegeben von bernd[^]*Nicht juristisch geprüft/);
  const form = new FormData();
  for (const [name, value] of [['adoption', 'open'], ['relation', 'open'], ['stance', 'watch'], ['reasoning', 'Grund'], ['line', 'phv']]) form.append(name, value);
  assert.deepEqual(classificationBody(form, 7, ['line', 'product']), { version_id: 7, adoption: 'open', relation: 'open', stance: 'watch', reasoning: 'Grund', scopes: { line: ['phv'], product: [] } });
});

test('Zeitstempel kurz nach Mitternacht zeigen den deutschen Tag', () => {
  const last = { recorded_at: '2026-12-24T23:30:00+00:00', result: 'failed', detail: 'x' };
  assert.match(decisionOverview({ courts: [], runs: [{ source: 'Bund', last }] }), /2026-12-25 gescheitert/);
});

const feed = (values = {}) => ({ id: 'ris', label: 'Gerichte <b>', provider: 'Bund', catch_up: 'Holt alles nach.', state: { code: 'ok', label: 'Aktuell' }, outages: [], completed_at: null,
  last: { recorded_at: '2026-12-24T23:30:00+00:00', result: 'complete', detail: '', found: 9, added: 2, changed: 1, withdrawn: 0, open_documents: 0 }, ...values });

test('Aktualisierung hat eine eigene Adresse vor den Rechtsakten', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/aktualisierung'), { area: 'internal', page: 'legal', updates: true });
});

test('Stand der Abrufe nennt offene Dokumente, Meldungen und den deutschen Tag', () => {
  const partial = feed({ state: { code: 'partial', label: 'Unvollständig' }, last: { ...feed().last, result: 'partial', detail: 'Abgelehnt <x>', open_documents: 4 } });
  const html = statusSection({ feeds: [feed(), partial, feed({ last: null, state: { code: 'never', label: 'Noch kein Lauf' } })], automatic: true });
  assert.match(html, /Gerichte &lt;b&gt;[^]*2026-12-25[^]*2 neu, 1 geändert[^]*4 von 9 Dokumenten offen[^]*Abgelehnt &lt;x&gt;[^]*Noch kein Lauf/);
  assert.match(statusSection({ feeds: [], automatic: false }), /abgeschaltet/);
  assert.match(updateOverview([feed(), partial]), /1 von 2 Abrufen sind aktuell/);
  assert.match(updateOverview([feed()]), /Alle Abrufe sind aktuell/);
});

test('Ausfälle nennen Zeitraum und was nachgeholt wird', () => {
  const html = outageSection({ feeds: [feed({ outages: [{ since: '2026-12-10', until: null }, { since: '2026-12-01', until: '2026-12-05' }] })] });
  assert.match(html, /Seit 2026-12-10 kein[^]*Vom 2026-12-01 bis 2026-12-05 kein[^]*Holt alles nach/);
  assert.match(outageSection({ feeds: [feed()] }), /Keine Unterbrechung/);
});

test('Änderungsliste führt zum passenden Dokument', () => {
  const entry = (type, id) => ({ type, id, kind: 'Art', name: `${type} <b>`, source: 'Quelle', dated: '2026-12-01', recorded_at: '2026-12-24T10:00:00+00:00', change: { code: 'new', label: 'Neu' } });
  const html = changeList({ changes: [entry('act', 'vvg'), entry('decision', 'KORE1'), entry('position', 'bafin-x'), entry('adoption', '')], total: 4, page: 1, size: 25 });
  assert.match(html, /4 Änderungen[^]*#\/legal\/vvg"[^]*entscheidungen\/KORE1"[^]*aufsicht\/bafin-x"[^]*aufsicht\/uebernahmen"/);
  assert.doesNotMatch(html, /<b>/);
  assert.match(changeList({ changes: [], total: 0, page: 1, size: 25 }), /Keine Änderungen/);
});

const evidence = (values = {}) => ({ source: 'decision', id: 'KORE1', name: 'BGH <b>', language: 'de', place: '2', place_label: 'Rn. 2', quote: 'Wort <i>', cites: true, direction: { id: 'supports', label: 'Stützt' }, ...values });
const statement = (id, state, values = {}) => ({ id, statement: `Aussage ${id} <b>`, reasoning: 'Weil.', actor: 'anna', recorded_at: '2026-12-24T10:00:00+00:00', state: { id: state, label: state },
  evidence: [evidence()], reasons: [], broken: false, decisions: [], ...values });

test('Interpretationen haben eine eigene Adresse vor den Rechtsakten', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/interpretationen'), { area: 'internal', page: 'legal', interpretations: true });
});

test('Freigabe erscheint nur mit der Rolle legal und nur, wenn die Belege tragen', () => {
  const card = (item, allowed = true) => threadCard({ versions: [item] }, allowed);
  assert.match(card(statement(1, 'proposed')), /data-release="1">Freigeben[^]*data-reject="1"[^]*data-revise="1"/);
  assert.match(card(statement(1, 'recheck', { reasons: ['Neu <x>'] })), /Neu &lt;x&gt;[^]*Unverändert bestätigen/);
  assert.doesNotMatch(card(statement(1, 'recheck', { broken: true })), /data-release/);
  assert.doesNotMatch(card(statement(1, 'released')), /data-release/);
  assert.doesNotMatch(card(statement(1, 'proposed'), false), /data-release|data-reject/);
  assert.doesNotMatch(card(statement(1, 'proposed')), /<b>|<i>/);
});

test('Belege nennen Fundstelle, Rückruf und fehlenden Bezug', () => {
  const html = threadCard({ versions: [statement(2, 'released', { evidence: [evidence(), evidence({ source: 'position', id: 'bafin-x', quote: null, cites: false })] }), statement(1, 'superseded')] }, true);
  assert.match(html, /entscheidungen\/KORE1"[^]*Rn\. 2[^]*Wort &lt;i&gt;[^]*aufsicht\/bafin-x"[^]*gelöscht[^]*nicht erkennbar[^]*Frühere Fassungen \(1\)/);
  assert.match(threadCard({ versions: [statement(1, 'rejected')] }, true), /Aussage 1[^]*data-revise="1"/);
});

test('Leitsätze lassen sich als Beleg übernehmen', () => {
  const html = headnoteList({ items: [{ id: 'KORE1', court: 'BGH', kind: 'Urteil', decided_on: '2020-05-06', file_numbers: 'IV <b>', language: 'de', place: 'Leitsatz', text: 'Satz <i>' }], total: 1, page: 1, size: 10 });
  assert.match(html, /1 Leitsatz\.[^]*IV &lt;b&gt;[^]*Satz &lt;i&gt;[^]*data-cite="0"/);
  assert.match(headnoteList({ items: [], total: 0, page: 1, size: 10 }), /Kein gespeicherter Leitsatz/);
  assert.match(evidenceFields({ supports: 'Stützt', limits: 'Schränkt ein' }, { source: 'position', id: '"x', direction: 'limits', quote: '<' }), /value="position" selected[^]*&quot;x[^]*value="limits" selected[^]*&lt;/);
});

test('Vorschlag hat den Aufbau der Schnittstelle', () => {
  const row = { source: 'decision', id: 'KORE1', place: '2', quote: 'Wort', direction: 'supports' };
  assert.deepEqual(proposalBody(new Map([['statement', 'A'], ['reasoning', 'B']]), [(name) => row[name]], 7), { statement: 'A', reasoning: 'B', replaces: 7, evidence: [row] });
});

test('Übersicht zeigt Zustand, Anlass und Vorschrift', () => {
  const data = { interpretations: [statement(1, 'recheck', { act: 'vvg', key: 'p28', name: '§ 28 VVG', reasons: ['Neue Entscheidung'] })], counts: { recheck: 1 }, states: { recheck: 'Erneut zu prüfen' } };
  assert.match(interpretationsPage(data, 'recheck'), /value="recheck" selected>Erneut zu prüfen \(1\)[^]*#\/legal\/vvg\/p28"[^]*§ 28 VVG[^]*Neue Entscheidung/);
});

const finding = (state, values = {}) => ({ id: 3, point: 'consequence-1', point_text: 'Folge: <b>', result: { id: 'deviation', label: 'Abweichung' }, state: { id: state, label: state }, statement: 'Befund <i>', reasoning: 'Weil.',
  uncertainty: '', to_clarify: 'Prüfen <x>', author_kind: 'person', actor: 'anna', model: '', ruleset: '', recorded_at: '2026-12-24T10:00:00+00:00', provisions: [{ act: 'vvg', key: 'p28', name: '§ 28 VVG', quote: 'Text' }],
  interpretations: [], reservation: false, reasons: [], broken: false, decisions: [], ...values });
const subject = { kind: 'event', kind_label: 'Vorgang', code: 'general:x', title: 'Angebot <b>', state: 'planned', points: [{ id: 'consequence-1', label: 'Folge', text: 'Speichern <i>' }] };
const order = (values = {}) => ({ review: { id: 1, question: 'Zulässig?', on_date: '2026-12-25', actor: 'anna', recorded_at: '2026-12-24T10:00:00+00:00', outdated: '', subject, ...values }, can_decide: true, results: { fulfilled: 'Erfüllt' }, findings: [{ id: 1, versions: [finding('proposed')] }],
  provisions: [{ act: 'vvg', key: 'p28', name: '§ 28 VVG', title: 'Pflicht', text: 'Text', changed: false, interpretations: [{ id: 5, statement: 'Aussage <b>', state: { id: 'released', label: 'Freigegeben' } }], headnotes: [] }] });

test('Prüfaufträge haben eigene Adressen vor den Rechtsakten', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/pruefungen'), { area: 'internal', page: 'legal', reviews: true, id: undefined });
  assert.deepEqual(areaLocation('/intern', '#/legal/pruefungen/12'), { area: 'internal', page: 'legal', reviews: true, id: '12' });
});

test('Befund zeigt Vorbehalt, Klärung und Freigabe nur für die Rolle legal', () => {
  assert.match(findingCard(finding('proposed', { reservation: true }), true), /Unter Vorbehalt[^]*Folge: &lt;b&gt;[^]*Befund &lt;i&gt;[^]*#\/legal\/vvg\/p28"[^]*Prüfen &lt;x&gt;[^]*data-release="3"[^]*data-reject="3"/);
  assert.doesNotMatch(findingCard(finding('proposed'), false), /data-release|data-reject|<i>/);
  assert.doesNotMatch(findingCard(finding('recheck', { broken: true }), true), /data-release/);
  assert.match(findingCard(finding('proposed', { author_kind: 'agent', model: 'm<1>', ruleset: 'r1' }), true), /KI, m&lt;1&gt;, Regeln r1/);
});

test('Prüfauftrag bietet Punkte und Interpretationen, veraltet aber kein Formular', () => {
  assert.match(reviewPage(order()), /Angebot &lt;b&gt;[^]*Geplant[^]*value="consequence-1"[^]*Vor der Umsetzung zu klären[^]*name="interpretation" value="5"[^]*Speichern &lt;i&gt;/);
  const old = reviewPage(order({ outdated: 'Der Prüfgegenstand hat sich geändert.' }));
  assert.match(old, /Veraltet[^]*neuen Prüfauftrag[^]*data-renew/);
  assert.doesNotMatch(old, /data-propose|data-revise/);
});

test('Übersicht gruppiert Gegenstände und zeigt offene Befunde', () => {
  const data = { kinds: { draft: 'Entwurf', event: 'Vorgang' }, subjects: [{ ...subject }], draft_fields: { purpose: 'Zweck' }, drafts: [{ id: 4, title: 'Chat <b>', recorded_at: '2026-12-24T10:00:00+00:00', purpose: 'Fragen <i>' }],
    reviews: [{ ...order().review, counts: { recheck: 2, proposed: 0, released: 1 } }] };
  assert.match(subjectOptions(data), /^<optgroup label="Vorgang"><option value="event\|general:x">Angebot &lt;b&gt; – geplant/);
  assert.match(reviewsPage(data), /pruefungen\/1"[^]*2 erneut zu prüfen · 1 freigegeben[^]*data-draft="4"[^]*Fragen &lt;i&gt;/);
});

test('Befund hat den Aufbau der Schnittstelle', () => {
  const form = new Map([['point', ''], ['result', 'fulfilled'], ['statement', 'A'], ['reasoning', 'B'], ['uncertainty', ''], ['to_clarify', '']]);
  form.getAll = () => ['5'];
  assert.deepEqual(findingBody(form, [{ provision: 'vvg|p28', quote: 'Text' }], null), { point: '', result: 'fulfilled', statement: 'A', reasoning: 'B', uncertainty: '', to_clarify: '',
    provisions: [{ act: 'vvg', key: 'p28', quote: 'Text' }], interpretations: [5], replaces: null });
  assert.match(quoteFields(order().provisions, { act: 'vvg', key: 'p28', quote: '<' }), /value="vvg\|p28" selected[^]*&lt;/);
});

const agentOrder = (state, answers = []) => ({ id: 1, task: 'review', review_id: 4, title: 'Angebot <b>', actor: 'anna', recorded_at: '2026-12-25T10:00:00+00:00', state: { id: state, label: state },
  runs: [{ model: 'm <1>', ruleset: 'r1', started_at: '2026-12-25T10:00:00+00:00', detail: 'Grund <i>', answers }] });

test('KI-Agent hat eine eigene Adresse', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/ki-agent'), { area: 'internal', page: 'legal', agent: true });
});

test('Urteilsvorhersage zeigt Trefferquote und Vergleichswerte nebeneinander', () => {
  assert.deepEqual(areaLocation('/intern', '#/legal/ki-agent/vorhersage/3'), { area: 'internal', page: 'legal', agent: true, id: '3' });
  const group = { cases: 90, correct: 0.6, low: 0.5, high: 0.69, baseline: 0.33, simple: 0.51 }, row = { dismissed: 20, partly: 5, granted: 3, undecidable: 1, unusable: 1 };
  const figures = { ...group, matrix: { dismissed: row, partly: row, granted: row }, undecidable: 0.01, usable: 0.99, provisions: 0.7, provisions_chance: 0.4, missing: 2, milliseconds: 90000,
    after: { ...group, cases: 0 }, before: group };
  const run = { id: 3, set_id: 1, model: 'm <b>', ruleset: 'r', knowledge: '2025-06-30', with_law: true, started_at: '2026-12-25T10:00:00+00:00', answered: 90, size: 92, state: 'not_better', figures };
  const sets = [{ id: 1, ruleset: 'r', recorded_at: run.started_at, cases: 92, oldest: '2020-01-01', newest: '2026-01-01', suitable: 605, skipped: [{ label: 'Kurz <i>', count: 1200 }] }];
  const page = agentPage({ ready: true, model: 'm', hint: '', orders: [], prediction_sets: sets, predictions: [run, { ...run, id: 4, state: 'open', figures: null, with_law: false }] });
  assert.match(page, /vorhersage\/3">m &lt;b&gt;[^]*Kein belegter Vorsprung[^]*60 %[^]*50 % bis 69 %[^]*33 %[^]*51 %[^]*Keine Fälle[^]*ohne Vorschriften[^]*90 von 92 Fällen[^]*92 von 605[^]*1\.200: Kurz &lt;i&gt;/);
  const item = { decision: 'nrw-1', name: 'LG <u>', decided_on: '2025-01-02', expected: 'Stattgegeben', result: '', correct: false, reasoning: '<script>', detail: 'Aufbau', cited: ['§ 28 VVG'], chosen: [] };
  assert.match(predictionPage({ ...run, cases: [item] }), /70 % nennt auch das Gericht, bei blindem Griff wären es 40 %[^]*2 Fälle, weil[^]*<strong>20<\/strong>[^]*LG &lt;u&gt;[^]*Falsch[^]*nichts Verwertbares[^]*&lt;script&gt;[^]*gewählt: keine[^]*§ 28 VVG/);
  assert.doesNotMatch(predictionPage({ ...run, with_law: false, figures: { ...figures, provisions: null }, cases: [item] }), /blindem Griff|Vom Modell gewählt/);
});

test('KI-Agent nennt den Hinderungsgrund oder nimmt einen Auftrag an', () => {
  assert.doesNotMatch(agentPanel({ ready: false, model: '', hint: 'Kein <b> Modell', orders: [] }, 'Prüfen'), /data-order|<b>/);
  assert.match(agentPanel({ ready: true, model: 'm', hint: '', orders: [] }, 'Prüfen'), /keine Kundendaten[^]*data-order>/);
  assert.match(agentPanel({ ready: true, model: 'm', hint: '', orders: [agentOrder('waiting')] }, 'Prüfen'), /data-order disabled[^]*data-refresh/);
  assert.equal(authorText({ actor: 'KI-Agent', author_kind: 'agent', model: '<m>', ruleset: 'r1' }), 'KI-Agent (KI, &lt;m&gt;, Regeln r1)');
  assert.equal(authorText({ actor: 'anna', author_kind: 'person' }), 'anna');
});

test('Protokoll und Messungen sind lesbar und maskiert', () => {
  const answers = [{ outcome: 'stored', outcome_label: 'Als Entwurf gespeichert', attempt: 2, target_text: 'Folge: <u>', detail: '', reasoning: '', milliseconds: 1500 },
    { outcome: 'not_applicable', outcome_label: 'Nicht anwendbar', attempt: 1, target_text: '', detail: '', reasoning: 'Kein Bezug <p>', milliseconds: 0 }];
  const checks = [{ model: 'm', ruleset: 'r1', cases: 'c1', passed: false, recorded_at: '2026-12-25T10:00:00+00:00', figures: { cases: 2, correct: 0.5, usable: 1, first: 1, careful: 0, milliseconds: 3000,
    wrong: [{ id: 'a', expected: 'unclear', result: null }] } }];
  assert.match(agentPage({ ready: true, model: 'm', hint: '', orders: [agentOrder('done', answers)], prediction_sets: [], predictions: [],
    applications: [{ name: 'Aufträge <b>', assigned: null, state: 'Kein Modell' }] }) + checkSection(checks),
    /Aufträge &lt;b&gt;[^]*Keines[^]*pruefungen\/4">Angebot &lt;b&gt;[^]*1 als Entwurf gespeichert · 1 nicht anwendbar · 1,5 s[^]*Grund &lt;i&gt;[^]*nach Rückfrage: Folge: &lt;u&gt;[^]*Kein Bezug &lt;p&gt;[^]*Nicht bestanden[^]*50 % richtig[^]*1,5 s je Fall[^]*nichts Verwertbares/);
});

test('Benchmark nennt Maßstab, Abstand und Kosten', () => {
  const row = { model: 'gross <b>', kind: 'reference', kind_label: 'Frontier-Modell', recorded_at: '2026-12-25T10:00:00+00:00', cases: 16, correct: 1, careful: 1, passed: true, milliseconds: 160000, cost_usd: 1.5, yardstick: true, gap: null };
  const own = { ...row, model: 'klein', kind: 'candidate', kind_label: 'Eigener Betrieb', correct: 0.5, passed: false, cost_usd: null, yardstick: false, gap: { cases: 16, better: 0, worse: 8, clear: true } };
  const guess = { ...row, low: 0.5, high: 0.7, knowledge: '2026-06-30', after: { cases: 0 } };
  const page = benchmarkSection({ agent: [row, own, { ...own, gap: { cases: 16, better: 1, worse: 2, clear: false } }], prediction: [guess, { ...guess, knowledge: '', yardstick: false }] });
  assert.match(page, /gross &lt;b&gt;[^]*<strong>Maßstab[^]*10 s[^]*1,50 \$[^]*klein[^]*Belegbar schlechter[^]*8 nur beim Maßstab[^]*Eigener Betrieb<\/td><\/tr>[^]*Kein belegter Unterschied[^]*50 % bis 70 %[^]*Keine Fälle[^]*Trainingsstand unbekannt[^]*Noch kein Maßstab/);
  assert.equal(benchmarkSection({ agent: [], prediction: [] }).match(/Noch kein Modell gemessen/g).length, 2);
});

test('Kennungen aus Nordrhein-Westfalen führen zur Entscheidung', () => {
  const id = 'nrw-olgs-koeln-j2020-9_U_1_20_Urteil_20200506';
  assert.deepEqual(areaLocation('/intern', `#/legal/entscheidungen/${id}`), { area: 'internal', page: 'legal', decisions: true, id });
});

test('zeigt den Stand der Rechtsprüfung je Beendigung und bietet nur fehlende Aufträge an', () => {
  const item = { title: 'Tod <b>', legal_basis: '§ 80 VVG', state_label: 'Kein Prüfauftrag', review_id: null, orderable: true };
  assert.equal(terminationPanel([]), '');
  assert.match(terminationPanel([item]), /Tod &lt;b&gt;[^]*§ 80 VVG[^]*Einen Prüfauftrag anlegen/);
  const done = terminationPanel([{ ...item, state_label: 'Befund offen', review_id: 7, orderable: false }]);
  assert.match(done, /pruefungen\/7">Befund offen/);
  assert.doesNotMatch(done, /data-orders/);
  assert.match(automationPanel([item]), /Automatisierungen[^]*\/technik#\/staff-tasks[^]*data-orders="automation-reviews">Einen Prüfauftrag/);
});
