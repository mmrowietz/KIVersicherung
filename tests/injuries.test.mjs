import assert from 'node:assert/strict';
import test from 'node:test';
import { annuityCard, claimView, commissionFields, fileView, injuryRequest, overviewView, previewView } from '../webapp/internal-workspace/injuries.mjs';
import { parseRoute } from '../webapp/navigation.mjs';

const BAD = '<img src=x onerror=alert(1)>';
const form = (entries) => { const data = new FormData(); entries.forEach(([name, value]) => data.append(name, value)); return data; };
const annuity = (more = {}) => ({ id: 3, number: 'RENTE-000003', state: 'proposed', state_label: 'Wartet', amount: '300.00', currency: 'EUR', recipient_name: BAD, next_due: null, review_due: null, reserve: null, ends_on: null,
  open_decision: { id: 9, kind: 'start', recorded_by: 'anna' }, reserves: [], reviews: [], payments: [],
  decisions: [{ id: 9, kind: 'start', kind_label: 'Festsetzung', recorded_by: 'anna', amount: '300.00', starts_on: '2027-01-01', ends_on: null, iban: 'DE** 1', reason: BAD, state_label: 'Offen' }], ...more });
const claim = (more = {}) => ({ id: 'c-1', number: 'SCH-1', reviewer: 'anna', total: '0.00', approved: '0.00', threshold: '50000.00', blocked: null, actuary: 'vera', max_fee: '5000', admitted: true, staff: ['anna', 'lena'],
  items: [{ position: 1, label: 'Personenschaden', injury: true, insured: true, granted: null, paid: '0.00', coverage_limit: null, file: null, readable: false }], large_losses: [], annuities: [], commissions: [],
  fields: { property: 'Sachen', medical: 'Medizin' }, questions: { property: { repair_cost: 'Kosten?' }, medical: { lasting: 'Dauer?' } }, findings: { supports: 'Bestätigt' }, reviews: { unchanged: 'Unverändert' },
  entries: { injury: 'Verletzung' }, scopes: { single: 'Eine Anfrage' }, ...more });

test('the address names a claim', () => {
  assert.deepEqual(parseRoute('#/injuries'), { page: 'injuries' });
  assert.deepEqual(parseRoute('#/injuries/ab-12'), { page: 'injuries', id: 'ab-12' });
});

test('a decision is offered only to a third person after the reserve', () => {
  const context = (user) => ({ user, actuary: 'vera', reviews: {} }), open = annuity(), reserves = [{ decision_id: 9, recorded_by: 'vera', amount: '9000', note: 'Tafel' }];
  assert.doesNotMatch(annuityCard(open, context('bernd')), /data-action="decide"/);
  assert.match(annuityCard(open, context('vera')), /data-action="reserve"/);
  assert.doesNotMatch(annuityCard(open, context('bernd')), /data-action="reserve"/);
  const ready = annuity({ reserves });
  assert.match(annuityCard(ready, context('bernd')), /data-action="decide"[^>]*data-decision="9"/);
  for (const user of ['anna', 'vera']) assert.doesNotMatch(annuityCard(ready, context(user)), /data-action="decide"/);
  assert.match(annuityCard(annuity({ state: 'running', open_decision: null }), context('bernd')), /data-action="review"[\s\S]*data-action="change"[\s\S]*data-action="end"/);
});

test('texts from outside never become markup', () => {
  const file = { position: 1, notice: 'Hinweis', entries: [{ kind_label: 'Verletzung', recorded_at: '2027-01-01T10:00:00+00:00', recorded_by: 'anna', content: BAD }], consents: [{ id: 1, source: BAD, scope: 'single', given_on: '2027-01-01', problem: null, ended_at: null }],
    documents: [{ id: 'd"1', file_name: BAD, origin_label: 'Selbst', recorded_at: '2027-01-01T10:00:00+00:00', released_for: [] }] };
  const html = [annuityCard(annuity(), { user: 'a', actuary: null, reviews: {} }), fileView(file, claim(), 'c-1/health/1'), commissionFields(claim(), 'medical', file),
    previewView({ labels: { facts: 'Sachverhalt' }, content: { facts: BAD }, sha256: 'x"' })].join('');
  assert.doesNotMatch(html, /<img/);
  assert.match(html, /d&quot;1/);
});

test('the health file shows its content only after opening', () => {
  const item = { ...claim().items[0], file: { opened_on: '2027-01-01', members: ['anna'] }, readable: true };
  assert.match(claimView(claim({ items: [item] }), 'anna', false, null), /data-read="1"/);
  const closed = claimView(claim({ items: [{ ...item, readable: false }] }), 'lena', true, null);
  assert.doesNotMatch(closed, /data-read|data-action="entry"/);
  assert.match(closed, /data-action="members"/);
  assert.doesNotMatch(closed.split('data-action="members"')[1], /<option>lena</); // Die Geschäftsleitung trägt sich nicht selbst ein.
  assert.match(claimView(claim(), 'anna', false, null), /data-action="open-file"/);
  assert.doesNotMatch(claimView(claim({ admitted: false }), 'anna', false, null), /data-action="open-file"/);
});

test('only the reviewer changes the claim', () => {
  const own = claimView(claim(), 'anna', false, null), foreign = claimView(claim(), 'bernd', false, null);
  for (const action of ['large-loss', 'annuity', 'preview']) {
    assert.match(own, new RegExp(`data-action="${action}"`));
    assert.doesNotMatch(foreign, new RegExp(`data-action="${action}"`));
  }
});

test('management admits, others only look', () => {
  const data = (more) => ({ user: 'lena', claims: [], commissions: [], experts: [{ id: 1, name: BAD, field_label: 'Sachen', open: 0, iban: 'DE**', admitted: true }], fields: {}, threshold: '50000.00', suitable: ['lena', 'anna'],
    admissions: { staff: [], history: [] }, access: null, ...more });
  const html = overviewView(data({ can_decide: true, access: [{ claim_id: 'c-1', recorded_at: '2027-01-01T10:00:00+00:00', recorded_by: 'bernd', position: 1, action_label: 'Gelesen', outcome: 'refused' }] }));
  assert.match(html, /data-action="admit-staff"[\s\S]*<option>anna<[\s\S]*Abgewiesen/);
  assert.doesNotMatch(html, /<option>lena<|<img/);
  assert.doesNotMatch(overviewView(data({ can_decide: false })), /data-action|Zugriffe auf/);
});

test('forms become requests', () => {
  const call = (dataset, entries) => injuryRequest(dataset, form(entries));
  assert.deepEqual(call({ action: 'annuity', target: 'c-1' }, [['position', '2'], ['recipient_name', ' Nora '], ['iban', 'DE1'], ['monthly', '100,50'], ['starts_on', '2027-01-01'], ['ends_on', ''], ['reason', 'Grund']]),
    ['/api/internal/injuries/claims/c-1/annuities', { position: 2, recipient_name: 'Nora', iban: 'DE1', starts_on: '2027-01-01', reason: 'Grund', monthly: '100.50', ends_on: null }]);
  assert.deepEqual(call({ action: 'result', target: '4' }, [['finding', ''], ['summary', 'Zurück']]), ['/api/internal/injuries/commissions/4/result', { outcome: 'withdrawn', finding: null, summary: 'Zurück' }]);
  assert.deepEqual(call({ action: 'withdrawal', target: 'c-1/health/1', consent: '7' }, [['reason', 'Brief']]), ['/api/internal/injuries/claims/c-1/health/1/withdrawal', { consent_id: 7, reason: 'Brief' }]);
  assert.deepEqual(call({ action: 'decide', target: '3', decision: '9' }, [['outcome', 'approved'], ['reason', '']])[1], { decision_id: 9, outcome: 'approved', reason: '' });
  assert.deepEqual(call({ action: 'preview', target: 'c-1' }, [['position', '1'], ['field', 'medical'], ['questions', 'a'], ['questions', 'b'], ['documents', 'd'], ['facts', 'F'], ['fee', '800'], ['due_on', '2027-02-01']]),
    ['/api/internal/injuries/claims/c-1/commissions/preview', { position: 1, field: 'medical', facts: 'F', due_on: '2027-02-01', fee: '800', questions: ['a', 'b'], documents: ['d'] }]);
});
