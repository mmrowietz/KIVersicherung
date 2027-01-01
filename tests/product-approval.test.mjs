import test from 'node:test';
import assert from 'node:assert/strict';
import { dossierCard, metricsPanel, productApprovalRequest, versionCard } from '../webapp/internal-workspace/product-approval.mjs';
import { signedOut } from '../webapp/shared/auth.mjs';

const shared = { channels: { public: 'Öffentlicher Auftritt' }, texts: { target_market: 'Zielmarkt', basis: 'Grundlage' }, opinions: { suitable: 'Keine Bedenken' }, max_text: 800 };
const version = { product: 'phv-demo', version: 'demo-3', name: '<b>', state: 'on_sale', state_label: 'Im Verkauf', release: { adopted: true, on: '2027-01-01' }, stop: null,
  channels: ['public'], review_on: '2027-04-01', findings: [], tariff: [], uses_age: true, excluded_draft: '' };
const dossier = { id: 4, version: 'demo-3', recorded_by: 'anna', recorded_at: '2027-01-01T00:00:00+00:00', sha256: 'a'.repeat(64), opinion: null, resolution: null, released: false,
  content: { channels: ['public'], target_market: 'x', basis: 'y' }, facts: { contents: [] }, tariff: [] };

test('Übernahme, Frist und Verkaufsstopp stehen an der Version', () => {
  const html = versionCard(version, { ...shared, can_stop: true });
  assert.match(html, /ohne Prüfung übernommen/);
  assert.match(html, /2027-04-01/);
  assert.match(html, /&lt;b&gt;/);
  assert.match(html, /data-stop/);
  assert.doesNotMatch(versionCard(version, { ...shared, can_stop: false }), /data-stop/);
});

test('Stellung nimmt nur die bestellte Person und nicht zu eigenen Unterlagen', () => {
  assert.match(dossierCard(dossier, { ...shared, can_advise: true, user: 'vera' }), /data-opinion="4"/);
  assert.doesNotMatch(dossierCard(dossier, { ...shared, can_advise: true, user: 'anna' }), /data-opinion/);
  assert.doesNotMatch(dossierCard(dossier, { ...shared, can_advise: false, user: 'max' }), /data-opinion/);
});

test('Kennzahlen mit zu kleiner Menge gelten nicht als in Ordnung', () => {
  const entry = { code: 'disputes', label: 'Einsprüche', value: 0.5, limit: 0.05, base: 2, minimum: 20, deviating: false };
  assert.match(metricsPanel([{ product_id: 'phv-demo', period_start: 'a', period_end: 'b', content: [entry] }]), /Zu wenige Fälle/);
});

test('die Formulare gehen an die passenden Pfade', () => {
  const values = new FormData();
  for (const name of ['target_market', 'excluded', 'basis', 'risks', 'tests', 'reason']) values.set(name, ' x ');
  values.append('channels', 'public');
  const key = { product: 'phv-demo', version: 'demo-3' };
  assert.deepEqual(productApprovalRequest({ stop: '', ...key }, values), ['/api/internal/product-approval/stops', { ...key, reason: 'x' }]);
  const [path, body] = productApprovalRequest({ dossier: '', ...key }, values);
  assert.equal(path, '/api/internal/product-approval/dossiers');
  assert.deepEqual([body.channels, body.risks], [['public'], 'x']);
});

test('eine abgelaufene Anmeldung wird erkannt, ein Netzfehler nicht damit verwechselt', async () => {
  assert.equal(await signedOut(async () => null), true);
  assert.equal(await signedOut(async () => ({ username: 'ida' })), false);
  assert.equal(await signedOut(async () => { throw new Error('offline'); }), false);
});
