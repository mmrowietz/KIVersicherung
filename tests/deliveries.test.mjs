import test from 'node:test';
import assert from 'node:assert/strict';
import { countText, deliveryCard, deliveryList } from '../webapp/internal-workspace/deliveries.mjs';
import { deliveryText, documentButtons } from '../webapp/documents-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const item = { id: 3, title: 'Schein <b>', state: 'failed', state_label: 'Fehlgeschlagen', failure_label: 'Fehler', attempts: 3,
  recorded_at: '2026-12-24T10:00:00+00:00', policy_id: 'p1' };

test('Versand ist nur intern erreichbar', () => {
  assert.equal(areaLocation('/intern', '#/deliveries').page, 'deliveries');
  assert.equal(areaLocation('/kundenportal', '#/deliveries').page, 'not-found');
});

test('Erneut versuchen gibt es nur nach Fehlschlägen', () => {
  assert.match(deliveryCard(item), /Schein &lt;b&gt;[^]*3 Versuche[^]*value="retry"[^]*value="close"/);
  const held = deliveryCard({ ...item, state: 'held', attempts: 0, failure_label: null });
  assert.doesNotMatch(held, /retry|null|0 Versuche/);
  assert.match(held, /value="close"/);
});

test('Liste nennt nicht angezeigte Aufträge und Anzahlen', () => {
  assert.match(deliveryList({ deliveries: [item], total: 5 }), /4 weitere/);
  assert.match(deliveryList({ deliveries: [], total: 0 }), /Kein Auftrag/);
  assert.match(countText({ pending: 1, held: 2, failed: 3, closed: 4, delivered: { portal: 5, post: 6 } }), /5 im Kundenportal, 6 per Post/);
});

test('Dokumente zeigen Weg und Tag der Zustellung', () => {
  assert.equal(deliveryText(null), '');
  assert.equal(deliveryText({ state_label: 'Versand steht aus' }), 'Versand steht aus');
  assert.match(documentButtons([{ id: 'd', title: 'A', recorded_at: '2026-12-24T10:00:00+00:00', delivery: { channel_label: 'Post', delivered_on: '2026-12-25' } }]),
    /2026-12-24 · A · zugestellt am 2026-12-25 \(Post\)/);
});
