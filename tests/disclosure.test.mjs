import test from 'node:test';
import assert from 'node:assert/strict';
import { caseCard, caseView, disclosureRequest, measureOptions, openForm } from '../webapp/internal-workspace/disclosure-cases.mjs';
import { adjustmentNotice, hearingNotice, ownCases, riskEndMessage, riskEndRequest } from '../webapp/shared/disclosure.mjs';
import { parseRoute } from '../webapp/navigation.mjs';

const data = { kinds: { false_statement: 'Falsche Angabe im Antrag', risk_increase: 'Gefahrerhöhung' }, causes: { own: 'Durch den Kunden' }, faults: { slight: 'Einfach fahrlässig', intent: 'Vorsätzlich' },
  measures: { adjust: 'Vertrag anpassen' }, positions: { confirmed: 'Stimmt', disputed: 'Stimmt nicht' }, max_text: 1000 };
const measure = (code, written = true) => ({ measure: code, label: code, basis: '§ 19 VVG', act_until: '2027-01-28', written });
const item = { id: 3, policy_id: 'P1', customer_name: '<b>Ada', kind: 'false_statement', kind_label: 'Falsche Angabe im Antrag', state: 'decision', state_label: 'Entscheidung offen', cause: null,
  stated: { family: 'Single' }, actual: { family: 'Couple' }, occurred_on: '2026-09-01', known_on: '2027-01-01', evidence: 'Brief', deception: null, act_until: '2027-01-28', last_day: '2027-01-28',
  finding: { premium_before: '50.38', premium_after: '68.85', currency: 'EUR', increase: '36.7', insurable: true, notified: true, acceptance_reason: '' },
  hearing: { answer_until: '2027-01-19' }, answers: [], decisions: [], result: null, letter: null, letter_problem: null,
  options: [{ fault: 'slight', label: 'Einfach fahrlässig', measures: [measure('waive', false), measure('adjust')] }, { fault: 'intent', label: 'Vorsätzlich', measures: [measure('rescind')] }] };
const values = (entries) => new Map(Object.entries(entries));

test('Die Folgen richten sich nach dem gewählten Verschulden', () => {
  assert.deepEqual(measureOptions(item, 'intent').map((entry) => entry.value), ['rescind']);
  assert.match(measureOptions(item, 'slight')[1].label, /bis 2027-01-28, mit Unterschrift/);
  assert.deepEqual(measureOptions(item, 'fraud'), []);
  const html = caseView(item, data);
  assert.match(html, /data-decide="3"/);
  assert.match(html, /&lt;b&gt;Ada/);
  assert.match(html, /Single/);
});

test('Während der Anhörung und nach dem Abschluss lässt sich nichts entscheiden', () => {
  const waiting = caseView({ ...item, state: 'hearing', options: [] }, data);
  assert.doesNotMatch(waiting, /data-decide/);
  assert.match(waiting, /data-disclosure-answer="3"/);
  const closed = caseView({ ...item, state: 'closed', options: [], outcome_label: 'Angepasst', result: { recorded_at: '2027-01-20T10:00:00+00:00', reason: 'x', contract_day: '2026-09-01' } }, data);
  assert.doesNotMatch(closed, /data-disclosure-answer/);
  assert.match(closed, /Wirksam ab 2026-09-01/);
});

test('Unterschrieben wird genau das gezeigte Schreiben', () => {
  const html = caseView({ ...item, state: 'signature', decisions: [{ act_until: '2027-01-28', recorded_at: '2027-01-20T10:00:00+00:00', recorded_by: 'anna', fault: 'slight', measure: 'adjust', reason: 'y' }],
    letter: { title: 'Anpassung', lines: ['<i>'], sha256: 'abc' } }, data);
  assert.match(html, /data-sha256="abc"/);
  assert.match(html, /&lt;i&gt;/);
  assert.deepEqual(disclosureRequest({ sign: '3', sha256: 'abc' }, values({})), ['/api/internal/disclosure-cases/3/signature', { sha256: 'abc' }]);
});

test('Ein neuer Fall sendet nur ausgefüllte Angaben', () => {
  const entries = { kind: 'false_statement', policy_id: ' P1 ', cause: 'own', occurred_on: '2026-01-01', known_on: '2027-01-01', birth_date: '', family: '', children: '0', evidence: 'Brief', deception: '' };
  const [path, body] = disclosureRequest({}, values(entries));
  assert.equal(path, '/api/internal/disclosure-cases');
  assert.deepEqual(body, { policy_id: 'P1', case: { kind: 'false_statement', cause: null, occurred_on: null, known_on: '2027-01-01', actual: { children: 0 }, evidence: 'Brief', deception: null } });
  const increase = disclosureRequest({}, values({ ...entries, kind: 'risk_increase' }))[1].case;
  assert.deepEqual([increase.cause, increase.occurred_on], ['own', '2026-01-01']);
  assert.match(openForm(data), /Der Kunde liest diesen Text/);
});

test('Die Karte nennt den letzten Tag für ein Schreiben', () => {
  assert.match(caseCard(item), /spätestens am 2027-01-28/);
  assert.match(caseCard({ ...item, state: 'hearing' }), /bis 2027-01-19 Stellung/);
});

test('Der Kunde sieht Anhörung, Beitrag und Ergebnis', () => {
  const own = { id: 3, kind_label: 'Falsche Angabe', stated: { family: 'Single' }, actual: { family: 'Couple' }, evidence: '<u>', insurable: true, premium_before: '50.38', premium_after: '68.85', currency: 'EUR',
    answers: [], open: true, answer_until: '2027-01-19', outcome_label: null };
  const html = ownCases({ ...data, cases: [own] });
  assert.match(html, /68\.85 EUR mit der neuen Angabe/);
  assert.match(html, /&lt;u&gt;/);
  assert.match(html, /data-disclosure-answer="3"/);
  assert.doesNotMatch(ownCases({ ...data, cases: [{ ...own, open: false, outcome_label: 'Angepasst' }] }), /<form/);
  assert.equal(hearingNotice({ disclosure_answer_until: null }), '');
  assert.match(hearingNotice({ disclosure_answer_until: '2027-01-19' }), /^<p data-hearing-notice>.*2027-01-19/);
  assert.equal(adjustmentNotice(null), '');
});

test('Meldungen zum Wegfall des Risikos', () => {
  assert.deepEqual(riskEndRequest('risk_lapsed', values({ reason: 'abroad', lapsed_on: '2027-02-01' })), { kind: 'risk_lapsed', facts: { reason: 'abroad', lapsed_on: '2027-02-01' } });
  assert.equal(riskEndRequest('double_insurance', values({ insurer: 'A', other_start: '2026-01-01' })).facts.unaware, false);
  assert.match(riskEndMessage({ outcome: 'rejected', reason: 'Grund.', contract_day: null }), /läuft weiter. Grund/);
});

test('Ein Fall hat eine eigene Adresse', () => {
  assert.deepEqual(parseRoute('#/disclosure-cases/12'), { page: 'disclosure-cases', id: '12' });
  assert.deepEqual(parseRoute('#/disclosure-cases'), { page: 'disclosure-cases' });
});
