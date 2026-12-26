import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { conversationRows, conversationView as ownView } from '../webapp/customer-portal/mailbox.mjs';
import { conversationView, workList } from '../webapp/internal-workspace/mailbox.mjs';
import { MAX_FILE_BYTES, fileSection, fileText, momentOf, sizeText, topicOptions, upload, uploadMessage } from '../webapp/shared/mailbox.mjs';
import { customerLinks } from '../webapp/customer-portal/navigation.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const at = '2026-12-24T23:30:00+00:00';
const file = { id: 'a/1', file_name: '<b>foto.jpg', size: 1_234_567, state: 'released', state_label: 'Geprüft', reason: 'Keine Beanstandung', recorded_at: at, sender: 'customer' };
const entry = (kind, more = {}) => ({ id: 1, kind, sender: 'customer', content: '<i>Text', recorded_at: at, file: null, ...more });
const item = { id: 'c1', subject: '<u>Frage', topic: 'claim', topic_label: 'Schaden SCH-1', state: 'waiting', state_label: 'Wartet', due_on: '2026-12-30',
  recorded_at: at, last_at: at, unread: 2, customer_name: 'Ada <Beispiel>', assignee: null, policy_id: 'p1', overdue: true, reads: [], staff: ['anton', 'bea'],
  entries: [entry('message'), entry('file', { content: null, file }), entry('message', { sender: 'insurer', recorded_by: 'bea' }),
    entry('note', { sender: 'insurer', recorded_by: 'bea', content: '<s>Notiz' }), entry('assignment', { sender: 'rule', content: null, assignee: 'anton' }),
    entry('escalation', { sender: 'rule', content: null })] };

test('Postfach ist in beiden Bereichen erreichbar', () => {
  assert.equal(areaLocation('/kundenportal', '#/mailbox').page, 'mailbox');
  assert.equal(areaLocation('/intern', '#/mailbox').page, 'mailbox');
  const app = readFileSync(new URL('../webapp/app.js', import.meta.url), 'utf8');
  assert.ok(customerLinks.some(([id, title]) => id === 'mailbox' && title === 'Postfach'));
  assert.match(app, /showUnread\(\)/);
});

test('Kundenansicht maskiert Texte und nennt Frist und neue Nachrichten', () => {
  const html = ownView({ ...item, entries: item.entries.slice(0, 3) }) + conversationRows([item]);
  assert.doesNotMatch(html, /<i>|<b>|<u>|bea/);
  assert.match(html, /Wir antworten bis 2026-12-30/);
  assert.match(html, /2 neu/);
  assert.match(html, /KI Versicherung/);
  assert.match(conversationRows([]), /Noch keine Nachricht/);
});

test('Interne Ansicht zeigt Notiz, Zuständigkeit und Überfälligkeit', () => {
  const html = conversationView(item);
  assert.doesNotMatch(html, /<i>|<b>|<u>|<s>|<Beispiel>/);
  assert.match(html, /Interne Notiz: [^]*Zuständig: [^]*Frist überschritten/);
  assert.match(html, /Überfällig seit 2026-12-30[^]*niemand zuständig[^]*2 ungelesen/);
  assert.match(html, /data-claim="close"/);
  assert.doesNotMatch(conversationView({ ...item, state: 'closed', due_on: null }), /data-claim="close"/);
  assert.match(workList({ waiting: [item], others: [], total: 4 }), /Wartet auf Antwort \(1\)[^]*3 ältere/);
});

test('Nur geprüfte Dateien haben einen Link', () => {
  assert.match(fileText(file, 'customer'), /href="\/api\/customer\/attachments\/a%2F1" download>&lt;b&gt;foto\.jpg \(1,2 MB\)/);
  for (const state of ['pending', 'blocked']) assert.doesNotMatch(fileText({ ...file, state, state_label: 'Nein' }, 'internal'), /href/);
  assert.match(fileSection([{ ...file, sender: 'insurer', recorded_by: 'bea' }], 'internal'), /intern von bea/);
  assert.doesNotMatch(fileSection([file], 'customer'), /vom Kunden/);
  assert.match(uploadMessage({ state: 'blocked', reason: 'Skript.' }), /nicht angenommen\. Skript/);
});

test('Hochladen prüft die Größe und überträgt den Namen kodiert', async (t) => {
  const calls = [];
  t.mock.method(globalThis, 'fetch', async (path, options) => { calls.push([path, options]); return { ok: true, json: async () => ({ attachment: { state: 'released' } }) }; });
  await assert.rejects(upload('/x', { size: 0, name: 'a' }), /auswählen/);
  await assert.rejects(upload('/x', { size: MAX_FILE_BYTES + 1, name: 'a' }), /zu groß/);
  assert.equal(calls.length, 0);
  const chosen = { size: 3, name: 'Schaden ä.pdf' };
  await upload('/x', chosen);
  assert.equal(calls[0][1].body, chosen);
  assert.deepEqual(calls[0][1].headers, { 'Content-Type': 'application/octet-stream', 'X-File-Name': 'Schaden%20%C3%A4.pdf' });
});

test('Zeit, Größe und Bezug sind lesbar', () => {
  assert.equal(momentOf(at), '2026-12-25, 00:30 Uhr');
  assert.deepEqual([sizeText(10), sizeText(45_000), sizeText(5_000_000)], ['1 KB', '45 KB', '5,0 MB']);
  assert.match(topicOptions([{ id: 'a"', label: '<Vertrag' }]), /value="a&quot;">&lt;Vertrag/);
});
