import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseRoute } from '../webapp/navigation.mjs';
import { caseBanner, caseCard, dueText, worklistView } from '../webapp/internal-workspace/worklist.mjs';

const item = { title: 'Schaden <S-1>', reason: 'Über die Deckung entscheidet eine Person.', label: 'Schaden', href: '#/claims/abc', role: 'internal',
  due_on: '2027-01-29', source: 'law', basis: '§ 14 Abs. 2 VVG', overdue: false, reminded: false };

test('eine Frist nennt Herkunft und Grundlage', () => {
  assert.equal(dueText(item), 'Bis 2027-01-29 (gesetzliche Frist: § 14 Abs. 2 VVG)');
  assert.match(dueText({ ...item, overdue: true, source: 'own' }), /^Überfällig seit .*eigene Frist/);
  assert.equal(dueText({ due_on: null }), 'Ohne Frist');
});

test('ein Fall führt auf seine Seite und wählt nichts vor', () => {
  const card = caseCard({ ...item, reminded: true, role: 'management' });
  assert.match(card, /href="#\/claims\/abc"/);
  assert.match(card, /Schaden &lt;S-1&gt;/);
  assert.match(card, /Rolle management nötig · Erinnerung an die Geschäftsleitung/);
  assert.doesNotMatch(card, /<input|<select|checked/);
});

test('die Vertretung legt nur die Geschäftsleitung fest', () => {
  const data = { cases: [], kinds: [{ code: 'claim', label: 'Schaden', count: 0 }], staff: ['anna'], deputies: {} };
  assert.doesNotMatch(worklistView({ ...data, can_assign: false }), /data-kind/);
  assert.match(worklistView({ ...data, can_assign: true }), /data-kind="claim"/);
});

test('Grund und Frist stehen über der Seite des gewählten Falls', () => {
  const shown = [], content = { insertAdjacentHTML: (_, html) => shown.push(html) };
  const storage = { getItem: () => JSON.stringify(item) };
  caseBanner(content, '#/claims/other', storage);
  caseBanner(content, item.href, storage);
  assert.equal(shown.length, 1);
  assert.match(shown[0], /Über die Deckung/);
});

test('Adressen einzelner Fälle', () => {
  assert.deepEqual(parseRoute('#/claims/abc-1'), { page: 'claims', id: 'abc-1' });
  assert.deepEqual(parseRoute('#/disputes'), { page: 'disputes' });
  assert.deepEqual(parseRoute('#/worklist'), { page: 'worklist' });
});
