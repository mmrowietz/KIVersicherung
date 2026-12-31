import test from 'node:test';
import assert from 'node:assert/strict';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { statusPage, stepList } from '../webapp/technical-workspace/project-status.mjs';

const step = (id, state, extra = {}) => ({ id, title: `Schritt <${id}>`, area: 'KI', size: 'M', state: { id: state, label: state }, rest: '', model: '', docs: ['plan.md'], blockers: [], ...extra });
const decision = { id: 'E7', question: 'Wie <viel>?', answer: '', holds: [3], docs: [], state: { id: 'open', label: 'Offen' } };
const data = { total: 3, done: 1, todos: [{ title: 'Freigeben', why: 'Weil', where: 'Intern', href: '/intern#/oversight', role: 'legal' }], open_decisions: [decision], decisions: [decision],
  entries: [{ id: 'AP-1', area: 'KI', title: 'Idee', state: { id: 'done', label: 'Fertig' }, steps: [1], note: '', docs: [] }],
  groups: [['next', [step(2, 'approved')]], ['blocked', [step(3, 'approved', { blockers: [{ ref: 'E7', text: 'Wie <viel>?' }, { ref: '', text: 'Freigabe' }] })]], ['proposed', []], ['postponed', []], ['done', [step(1, 'done')]]]
    .map(([id, steps]) => ({ id, label: id, steps })) };

test('der Projektstand gehört nur zum technischen Arbeitsplatz', () => {
  assert.equal(areaLocation('/technik', '#/project-status').page, 'project-status');
  assert.equal(areaLocation('/intern', '#/project-status').page, 'not-found');
  assert.equal(areaLocation('/', '#/project-status').redirect, '/technik#/project-status');
  assert.equal(technicalLinks[0][0], 'project-status');
});

test('zuerst steht, was auf eine Person wartet, Fertiges ist eingeklappt', () => {
  const page = statusPage(data), at = (text) => page.indexOf(text);
  assert.ok(at('Wartet auf dich') < at('status-next') && at('status-next') < at('status-blocked') && at('status-blocked') < at('<details'));
  assert.match(page, /1 von 3 Schritten sind fertig\. 1 lassen sich/);
  assert.match(page, /href="\/intern#\/oversight">Freigeben/);
  assert.match(page, /Kein Vorschlag[^]*Schritt 3/);
});

test('Schritte nennen ihre Hindernisse und geben Texte nicht als HTML aus', () => {
  const list = stepList(data.groups[1].steps);
  assert.match(list, /<strong>E7:<\/strong> Wie &lt;viel&gt;\?[^]*<li>Freigabe/);
  assert.match(list, /Schritt &lt;3&gt;/);
  assert.equal(stepList([]), '<p>Keine Schritte.</p>');
});
