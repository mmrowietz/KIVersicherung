import test from 'node:test';
import assert from 'node:assert/strict';
import { adjustmentCard, contractList, previewForm, submitAdjustment } from '../webapp/internal-workspace/premium-adjustments.mjs';
import { claimNotice, increaseNotice, withdrawalNotice } from '../webapp/policies-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const item = { id: 3, product_version: 'demo-2', percent: '5.00', effective_at: '2027-02-01', recorded_by: 'anna', recorded_at: '2027-01-02T00:00:00+00:00',
  reason: '<Kosten>', policies: 4, increases: 3, previous_total: '200.00', total: '210.00', difference: '10.00', currency: 'EUR',
  outcome: null, adjusted: 0, skipped: 0, approvals: [] };

test('Beitragsanpassung gehört zur internen Steuerung', () => {
  assert.deepEqual(areaLocation('/intern', '#/premium-adjustments'), { area: 'internal', page: 'premium-adjustments' });
  assert.equal(areaLocation('/technik', '#/premium-adjustments').page, 'not-found');
  assert.equal(areaLocation('/kundenportal', '#/premium-adjustments').page, 'not-found');
});

test('Vorschau zeigt Anzahl und Beitragswirkung, beschließen können nur zwei Personen der Geschäftsleitung', () => {
  const other = adjustmentCard(item, 'bernd', true);
  assert.match(other, /4 Verträge, 3 davon mit höherem Beitrag/);
  assert.match(other, /200\.00 auf 210\.00 EUR, Unterschied 10\.00 EUR/);
  assert.match(other, /&lt;Kosten&gt;/);
  assert.match(other, /data-adjustment="approve"/);
  assert.match(adjustmentCard(item, 'carla', false), /nur die Geschäftsleitung/);
  assert.doesNotMatch(adjustmentCard(item, 'carla', false), /data-adjustment="approve"/);
  const own = adjustmentCard({ ...item, approvals: ['anna'] }, 'anna', true);
  assert.match(own, /eine Zustimmung von anna, eine zweite fehlt/);
  assert.doesNotMatch(own, /data-adjustment="approve"/);
  assert.match(own, /weitere Person/);
  assert.match(own, /data-adjustment="reject"/);
});

test('Nach der Entscheidung ist nur noch der Stand sichtbar', () => {
  const approved = adjustmentCard({ ...item, outcome: 'approved', decided_by: 'bernd', approvals: ['anna', 'bernd'], adjusted: 2, skipped: 1 }, 'carla');
  assert.match(approved, /beschlossen von anna und bernd, 2 angepasst, 1 entfallen, 1 offen/);
  assert.doesNotMatch(approved, /<form/);
  const rejected = adjustmentCard({ ...item, outcome: 'rejected', decided_by: 'bernd', decision_reason: 'Zu hoch' }, 'carla');
  assert.match(rejected, /verworfen von bernd: Zu hoch/);
});

test('Vertragsliste nennt Ergebnis, Frist und nicht gezeigte Verträge', () => {
  const html = contractList({ policies: 5, items: [
    { policy_id: 'p1', effective_at: '2027-03-01', previous_premium: '50.00', premium: '52.50', currency: 'EUR', outcome: 'adjusted', terminable_until: '2027-02-01' },
    { policy_id: 'p2', effective_at: '2027-04-01', previous_premium: '50.00', premium: '52.50', currency: 'EUR', outcome: 'skipped', decision_reason: 'Der Vertrag endet.' }] });
  assert.match(html, /p1 · ab 2027-03-01 · 50\.00 auf 52\.50 EUR · angepasst · Sonderkündigung bis 2027-02-01/);
  assert.match(html, /entfallen: Der Vertrag endet\./);
  assert.match(html, /3 weitere Verträge/);
});

test('Formular bietet nur Tarife mit Anpassungsregel und sendet Punkt statt Komma', () => {
  const versions = [{ product: 'phv', name: 'Demo', version: 'demo-2', adjustment_rules: { max_percent: '20' } }, { product: 'phv', name: 'Alt', version: 'alt' }];
  assert.match(previewForm(versions, '2027-01-01'), /value="phv\|demo-2"/);
  assert.doesNotMatch(previewForm(versions, '2027-01-01'), /phv\|alt/);
  assert.match(previewForm([], '2027-01-01'), /Kein Tarif/);
  const calls = [], send = (...args) => calls.push(args);
  submitAdjustment(send, 'preview', undefined, new Map([['tariff', 'phv|demo-2'], ['percent', '4,5'], ['effective_from', '2027-02-01'], ['reason', 'Kosten']]));
  submitAdjustment(send, 'approve', '3', new Map());
  submitAdjustment(send, 'reject', '3', new Map([['reason', 'Zu hoch']]));
  assert.deepEqual(calls, [
    ['/api/internal/premium-adjustments', { product: 'phv', version: 'demo-2', percent: '4.5', effective_from: '2027-02-01', reason: 'Kosten' }],
    ['/api/internal/premium-adjustments/3/approve', {}], ['/api/internal/premium-adjustments/3/reject', { reason: 'Zu hoch' }]]);
});

test('Sonderkündigung erscheint nur bei offenem Recht', () => {
  assert.equal(increaseNotice(null), '');
  const html = increaseNotice({ effective_at: '2027-03-01', terminable_until: '2027-02-01', previous_premium: '50.00', premium: '52.50', currency: 'EUR' });
  assert.match(html, /steigt zum 2027-03-01 von 50\.00 auf 52\.50 EUR/);
  assert.match(html, /bis einschließlich 2027-02-01/);
  assert.match(html, /data-action="special-cancellation"/);
});

test('Kündigung nach einem Schaden nennt Frist und zulässige Tage', () => {
  assert.equal(claimNotice(null), '');
  const html = claimNotice({ decided_on: '2027-01-01', terminable_until: '2027-02-05', earliest: '2027-01-02', latest: '2027-12-01' });
  assert.match(html, /Bis einschließlich 2027-02-05/);
  assert.match(html, /min="2027-01-02" max="2027-12-01"/);
  assert.match(html, /data-action="claim-cancellation"/);
});

test('Rücknahme der Kündigung erscheint nur, solange sie möglich ist', () => {
  assert.equal(withdrawalNotice({ cancelled_to: '2027-03-01', cancellation_withdrawable_until: null }), '');
  const html = withdrawalNotice({ cancelled_to: '2027-03-01', cancellation_withdrawable_until: '2027-02-28' });
  assert.match(html, /zum 2027-03-01 gekündigt\. Bis einschließlich 2027-02-28/);
  assert.match(html, /data-action="withdraw-cancellation"/);
});
