import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { internalLinks } from '../webapp/internal-workspace/navigation.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { staffChart, staffPage, taskPage, taskTable } from '../webapp/technical-workspace/staff-tasks.mjs';

const choice = (id, label) => ({ id, label, description: `Heißt ${label}` });
const review = { state_label: 'Kein Prüfauftrag', review_id: null, orderable: true };
const task = { code: 'claim-decision', area: 'claim', title: 'Entscheiden <b>', role: choice('required', 'Nötig'), verdict: choice('partly', 'Teilweise'), legal: choice('open', 'Offen'),
  duty: { ...choice('cases', 'In Fällen'), text: 'Bei <Kürzung>', provisions: [{ label: '§ 37 BDSG', act: 'bdsg', key: 'p37' }] },
  legal_text: 'Noch zu <klären>', provisions: [{ label: 'Art. 22 DSGVO', act: 'dsgvo', key: 'art22' }], today: 'Von Hand', proposal: 'Kleine Fälle', stays: 'Ablehnung', needs: ['Grenze'],
  recommended: true, review, events: [{ code: 'claim_decision', label: 'Entscheidung', state: 'implemented' }, { code: 'x', label: 'Später', state: 'planned' }] };
const own = { ...task, code: 'claim-entry', title: 'Melden', role: choice('channel', 'Ersatzweg'), verdict: choice('done', 'Läuft'), duty: { ...choice('open', 'Ungeklärt'), text: 'Nicht geprüft', provisions: [] }, recommended: false, review: null };
const data = { notice: 'Vorläufig', as_of: '2026-12-25', tasks: [task, own], roles: [task.role, own.role], verdicts: [task.verdict, own.verdict], duties: [task.duty, own.duty],
  areas: [{ id: 'claim', label: 'Schaden', counts: { required: 3, exception: 0, channel: 1, none: 0 } }, { id: 'term', label: 'Laufzeit', counts: { required: 0, exception: 0, channel: 0, none: 2 } }],
  principles: [{ title: 'Regel', text: 'Text', provisions: task.provisions, sources: [{ label: 'EuGH', href: '#/legal/entscheidungen/1' }] }] };

test('die Übersicht gehört zum technischen Arbeitsplatz, alte Adressen führen dorthin', () => {
  assert.deepEqual(areaLocation('/technik', '#/staff-tasks'), { area: 'technical', page: 'staff-tasks', id: undefined });
  assert.equal(areaLocation('/technik', '#/staff-tasks/claim-decision').id, 'claim-decision');
  assert.equal(areaLocation('/intern', '#/staff-tasks/claim-decision').redirect, '/technik#/staff-tasks/claim-decision');
  assert.equal(areaLocation('/', '#/staff-tasks').redirect, '/technik#/staff-tasks');
  assert.ok(technicalLinks.some(([id]) => id === 'staff-tasks') && !internalLinks.some(([id]) => id === 'staff-tasks'));
  assert.notEqual(areaLocation('/', '#/staff-tasks').page, 'staff-tasks');
});

test('Balken zeigen Anteile nur für vorhandene Vorgänge und nennen die Zahlen auch als Text', () => {
  const chart = staffChart(data.areas);
  assert.match(chart, /aria-label="Schaden\. Nötig: 3, Ersatzweg: 1"[^]*width:100%[^]*data-tip="Nötig: 3 von 4"/);
  assert.match(chart, /aria-label="Laufzeit\. Ohne Mitarbeitende: 2"[^]*width:50%/);
  assert.equal(chart.match(/staff-part /g).length, 3);
  assert.match(chart, /<td>Schaden<\/td><td>3<\/td><td>0<\/td><td>1<\/td><td>0<\/td>/);
});

test('Aufgaben lassen sich filtern und zeigen den Stand der Rechtsprüfung', () => {
  assert.match(taskTable(data), /Entscheiden &lt;b&gt;[^]*Kein Prüfauftrag[^]*Melden[^]*Nicht nötig/);
  assert.doesNotMatch(taskTable(data, { role: 'channel' }), /Entscheiden/);
  assert.match(taskTable(data, { role: 'channel', verdict: 'partly' }), /Keine Aufgabe/);
  const ordered = { ...data, tasks: [{ ...task, review: { state_label: 'Befund offen', review_id: 7, orderable: false } }] };
  assert.match(taskTable(ordered), /pruefungen\/7">Befund offen/);
  assert.doesNotMatch(staffPage(ordered), /veraltet/);
});

test('die Seite nennt Zahlen, Empfehlung, Leitplanken und offene Prüfaufträge', () => {
  const page = staffPage(data);
  assert.match(page, /Bei 1 von 2 Aufgaben[^]*2 von 6 laufen ohne[^]*Als Nächstes sinnvoll[^]*Kleine Fälle[^]*\/intern#\/legal\/dsgvo\/art22[^]*\/intern#\/legal\/entscheidungen\/1">EuGH[^]*Ein Prüfauftrag fehlt[^]*\/intern#\/legal\/pruefungen/);
});

test('rechtlicher Zwang ist je Aufgabe gekennzeichnet, filterbar und als vorläufig benannt', () => {
  assert.match(taskTable(data), /Rechtlicher Zwang \(vorläufig\)[^]*staff-duty-cases[^]*In Fällen[^]*staff-duty-open[^]*Ungeklärt/);
  assert.doesNotMatch(taskTable(data, { duty: 'open' }), /Entscheiden/);
  assert.match(staffPage(data), /bei 0 Aufgaben immer und bei 1 in bestimmten Fällen\. Bei 1 Aufgaben ist das ungeklärt/);
  assert.match(taskPage(data, 'claim-decision'), /Rechtlicher Zwang: In Fällen[^]*Bei &lt;Kürzung&gt;[^]*\/intern#\/legal\/bdsg\/p37[^]*Vorläufig/);
  assert.match(taskPage(data, 'claim-entry'), /Nicht geprüft/);
});

test('die Einzelansicht trennt Vorschlag, Rest und Rechtseinschätzung', () => {
  const page = taskPage(data, 'claim-decision');
  assert.match(page, /Von Hand[^]*Kleine Fälle[^]*Ablehnung[^]*Grenze[^]*Noch zu &lt;klären&gt;[^]*Vorläufig[^]*"#\/processes\/vorgaenge\/claim_decision[^]*Später<\/a> \(geplant\)/);
  assert.equal(taskPage(data, 'fehlt'), null);
});
