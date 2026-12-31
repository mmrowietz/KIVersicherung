import test from 'node:test';
import assert from 'node:assert/strict';
import { conversationView as ownView } from '../webapp/customer-portal/mailbox.mjs';
import { workRow } from '../webapp/internal-workspace/mailbox.mjs';
import { reviewBody, triageSection } from '../webapp/internal-workspace/triage.mjs';
import { letterBody, letterSection, marked } from '../webapp/internal-workspace/letters.mjs';
import { deadlineBadges, proceedingBody } from '../webapp/internal-workspace/proceedings.mjs';

const at = '2026-12-24T10:00:00+00:00', ready = { ready: true, hint: '' };
const mark = { matter: 'termination', label: 'Kündigung', urgent: true, origin: 'rule', confidence: null, quote: '<b>kündige' };
const triage = { marks: [mark], files: false, reason_needed: ['termination'], choices: [{ code: 'termination', label: 'Kündigung', urgent: true }, { code: 'other', label: 'Anderes', urgent: false }],
  review: null, received_on: '2026-12-24', obstacle: '', reading: false, run: null, answer: null };
const item = (more = {}, base = {}) => ({ state: 'waiting', unclassified: true, ...base, triage: { ...triage, ...more } });

test('Hinweise zeigen Textstelle und Herkunft, die Einordnung geht vor', () => {
  const html = triageSection(item(), ready);
  assert.match(html, /zuerst einordnen[^]*Eilig[^]*&lt;b&gt;kündige[^]*feste Regel[^]*2026-12-24/);
  assert.match(html, /value="termination" checked>[^]*value="other">/);
  assert.match(html, /data-claim="triage"[^]*erfunden/);
  const review = { matters: [{ label: 'Kündigung', step: 'Erfassen.' }], reason: null, recorded_by: 'bea', recorded_at: at, current: true };
  assert.match(triageSection(item({ review }, { unclassified: false }), ready), /Eingeordnet von bea[^]*Erfassen\.[^]*Einordnung ändern/);
  assert.equal(triageSection({ state: 'closed', triage }, ready), '');
  assert.match(triageSection(item({ marks: [{ ...mark, origin: 'model', confidence: 'Gering' }] }), ready), /Sicherheit laut Modell: Gering/);
});

test('Ohne bereites Modell steht der Grund statt des Knopfs', () => {
  for (const [more, status, text] of [[{}, { ready: false, hint: 'Kein Modell zugeordnet.' }, /Kein Modell zugeordnet/], [{}, null, /Stand ist nicht bekannt/],
    [{ obstacle: 'Gesundheit' }, ready, /Keine Einordnung mit KI: Gesundheit/], [{ reading: true }, ready, /liest die Nachricht/]]) {
    const html = triageSection(item(more), status);
    assert.match(html, text);
    assert.doesNotMatch(html, /data-claim="triage"/);
  }
});

test('Ein Entwurf nennt den Grund und lässt sich übernehmen', () => {
  const answer = { content: 'Guten Tag <x>', refusal: 'Nicht sicher genug.', sent: false, current: true };
  assert.match(triageSection(item({ answer }), ready), /Nicht sicher genug\.[^]*Guten Tag &lt;x&gt;[^]*data-take-draft/);
  assert.doesNotMatch(triageSection(item({ answer: { ...answer, content: null } }), ready), /data-take-draft/);
  for (const more of [{ sent: true }, { current: false }]) assert.doesNotMatch(triageSection(item({ answer: { ...answer, ...more } }), ready), /Guten Tag/);
});

test('Die Einordnung sendet alle gewählten Anliegen', () => {
  const form = new FormData();
  form.append('matters', 'termination'); form.append('matters', 'claim'); form.append('reason', '');
  assert.deepEqual(reviewBody(form), { matters: ['termination', 'claim'], reason: '' });
});

test('Eilige Anliegen sind in der Liste erkennbar', () => {
  const row = { id: '1', subject: 'x', last_at: at, urgent: true, unclassified: true };
  assert.match(workRow(row), /Eilig[^]*Einordnen/);
  assert.doesNotMatch(workRow({ ...row, urgent: false, unclassified: false }), /Eilig|Einordnen/);
});

test('Kunden erkennen eine automatische Antwort und erreichen eine Person', () => {
  const entry = { id: 1, kind: 'message', sender: 'insurer', content: 'Text', recorded_at: at, automatic: true };
  const view = { id: 'c', subject: 's', topic_label: 't', recorded_at: at, state: 'replied', entries: [entry] };
  assert.match(ownView(view), /automatische Antwort einer KI[^]*data-ask-person/);
  assert.doesNotMatch(ownView({ ...view, entries: [{ ...entry, automatic: false }] }), /automatische|data-ask-person/);
  assert.doesNotMatch(ownView({ ...view, state: 'waiting' }), /data-ask-person/);
});

const finding = { id: 4, code: 'period', code_label: 'Dauer', due_on: '2027-01-15', start: 7, length: 11, quote: 'zwei Wochen', needs_check: true, check: null, proposal: { kind: 'Frist', label: 'Antwort <b>', confidence: 'Hoch' } };
const letter = { id: 3, sender: 'Amtsgericht', received_on: '2027-01-01', served_on: '2027-01-01', content: 'binnen zwei Wochen <x>', recorded_by: 'anna', findings: [finding], pending: 1, reference: '12 C 3/27', closed: null, reading: false, obstacle: '', run: null };
const proceeding = (...letters) => ({ id: 'p1', state: 'pending', body: 'Amtsgericht', reference: null, letters });

test('Text eines Schreibens hebt jede Stelle hervor und maskiert den Rest', () => {
  assert.equal(marked(letter.content, [finding, { start: 9, length: 2 }]), 'binnen <mark>zwei Wochen</mark> &lt;x&gt;');
});

test('Eine offene Stelle lässt sich eintragen oder verwerfen, der Abschluss folgt danach', () => {
  const open = letterSection(proceeding(letter), 'd1');
  assert.match(open, /data-claim="letter-adopt" data-path="proceeding-letters\/3\/deadlines"[^]*Antwort &lt;b&gt;[^]*value="2027-01-15"[^]*letter-dismiss[^]*Noch zu prüfen: 1/);
  assert.match(open, /Aktenzeichen laut KI: 12 C 3\/27/);
  assert.doesNotMatch(open, /letter-close/);
  const check = { outcome: 'dismissed', outcome_label: 'Keine Frist', recorded_by: 'bea', reason: 'Gegenseite' };
  const checked = letterSection(proceeding({ ...letter, pending: 0, findings: [{ ...finding, check }] }), 'd1');
  assert.match(checked, /Keine Frist, bea: Gegenseite[^]*letter-close/);
  assert.doesNotMatch(checked, /letter-adopt/);
  const closed = letterSection(proceeding({ ...letter, pending: 0, closed: { recorded_by: 'bea' } }), 'd1');
  assert.match(closed, /geprüft von bea/);
  assert.doesNotMatch(closed, /letter-(close|adopt|reading)/);
  assert.match(letterSection(proceeding({ ...letter, reading: true }), 'd1'), /data-open="d1"/);
  assert.equal(letterSection({ id: 'p1', state: 'ended', letters: [] }, 'd1'), '');
});

test('Formulare zu Schreiben senden passende Werte', () => {
  assert.deepEqual(letterBody('letter-reading', { invented: 'on' }), { invented: true });
  assert.deepEqual(proceedingBody('letter-adopt', { finding_id: '4', label: 'a', due_on: 'b' }), { finding_id: 4, label: 'a', due_on: 'b' });
  assert.deepEqual(proceedingBody('letter-close', {}), {});
  assert.equal(letterBody('note', {}), null);
  assert.match(deadlineBadges({ deadline_alerts: [{ label: 'Schreiben von X', due_on: '2027-01-04', overdue: false, state: 'unread' }] }), /nicht geprüft/);
});
