import test from 'node:test';
import assert from 'node:assert/strict';
import { disputeRows, disputeView as ownView } from '../webapp/customer-portal/disputes.mjs';
import { disputeView, intakeFields, workList } from '../webapp/internal-workspace/disputes.mjs';
import { ownClaim } from '../webapp/customer-portal/claims.mjs';
import { decisionOptions } from '../webapp/shared/disputes.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { accountText } from '../webapp/payments-view.mjs';

const at = '2026-12-24T23:30:00+00:00';
const entry = (kind, more = {}) => ({ id: 1, kind, sender: 'customer', content: '<i>Text', channel: 'letter', received_on: '2026-12-20', recorded_by: 'anna', recorded_at: at, assignee: null, ...more });
const item = { id: 'e1', number: 'EIN-2026-000001', decision_kind: 'invoice', kind_label: 'Rechnung', decision: { label: 'Rechnung <b>1', day: '2026-12-01' }, state: 'open', state_label: 'In Bearbeitung',
  received_on: '2026-12-20', due_on: '2027-01-03', overdue: true, urgent: true, customer_name: 'Ada <Beispiel>', policy_id: 'p1', application_id: null, assignee: null, staff: ['bea', '<u>carl'],
  entries: [entry('statement'), entry('assignment', { sender: 'rule', content: null, assignee: 'bea' }), entry('escalation', { sender: 'rule', content: null }), entry('withdrawal', { content: null })] };

test('Einsprüche sind im Portal und intern erreichbar', () => {
  assert.equal(areaLocation('/kundenportal', '#/disputes').page, 'disputes');
  assert.equal(areaLocation('/intern', '#/disputes').page, 'disputes');
});

test('Kundenansicht maskiert Texte und nennt Frist und Rücknahme', () => {
  const html = ownView({ ...item, entries: [entry('statement')] }) + disputeRows([item]);
  assert.doesNotMatch(html, /<i>|<b>|anna/);
  assert.match(html, /Wir antworten bis 2027-01-03/);
  assert.match(html, /data-claim="withdrawal"/);
  assert.doesNotMatch(ownView({ ...item, state: 'withdrawn', due_on: null, entries: [] }), /data-claim/);
});

test('Akte zeigt Verlauf, Dringlichkeit und nur mögliche Zuständige', () => {
  const html = disputeView(item);
  assert.doesNotMatch(html, /<i>|<b>|<u>|<Beispiel>/);
  assert.match(html, /Überfällig<[^]*Vertrag endet bald<[^]*niemand zuständig[^]*Vorbringen, Brief[^]*Zuständig<[^]*Frist überschritten[^]*Rücknahme, Brief/);
  assert.match(disputeView({ ...item, decision_kind: 'insurer_cancellation', staff: [] }), /Niemand kommt infrage[^]*„legal“/);
  assert.doesNotMatch(disputeView({ ...item, state: 'withdrawn' }), /data-claim/);
  assert.match(workList({ open: [item], finished: [], total: 3 }), /Offen \(1\)[^]*2 ältere/);
});

test('Auswahl ist nach Art gruppiert, der Eingang verlangt Weg und Tag', () => {
  const html = decisionOptions([{ id: 'invoice:1', kind_label: 'Rechnung', label: 'A', day: '2026-01-01' }, { id: 'complaint:p', kind_label: 'Beschwerde', label: 'B', day: null }, { id: 'invoice:2', kind_label: 'Rechnung', label: 'C', day: '2025-01-01' }]);
  assert.equal(html.match(/<optgroup/g).length, 2);
  assert.match(html, /A, vom 2026-01-01[^]*C, vom[^]*>B</);
  assert.match(intakeFields([{ id: 'letter', label: 'Brief' }]), /name="channel" required[^]*max="\d{4}/);
});

test('Belastende Entscheidungen verweisen auf den Einspruch, Mahnungen zeigen das Ruhen', () => {
  const claim = (more) => ownClaim({ id: 'c', number: 'S', recorded_at: at, policy_id: 'p', occurred_on: '2026-01-01', status_label: 'x', outcome: 'insured', items: [{ outcome: 'insured', decision: null, paid: '0', ...more }] });
  assert.match(claim({ decision: { outcome: 'rejected' } }), /#\/disputes/);
  assert.match(claim({ outcome: 'not_insured' }), /#\/disputes/);
  assert.doesNotMatch(claim({ decision: { outcome: 'full', amount: '1' } }), /#\/disputes/);
  const text = accountText({ currency: 'EUR', invoices: [], payments: [], refunds: [], balance: '0', overdue: '0', credit: '0',
    dunning: { hold: null, cases: [{ status: 'running', disputed: true, notices: [{ effective_at: 'a', stage: 1, amount: '1', currency: 'EUR', deadline: 'b' }] }] } });
  assert.match(text, /ruht wegen eines Einspruchs/);
});
