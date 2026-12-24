import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewCard, reviewList } from '../webapp/internal-workspace/event-reviews.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const item = { id: 4, policy_id: 'p<1>', label: 'Vertrag beendet', origin_label: 'Import', occurred_at: '2027-01-01',
  recorded_at: '2026-12-24T10:00:00+00:00', reason: 'Bitte <prüfen>' };

test('Prüfliste ist nur intern erreichbar', () => {
  assert.equal(areaLocation('/intern', '#/event-reviews').page, 'event-reviews');
  assert.equal(areaLocation('/technik', '#/event-reviews').page, 'not-found');
  assert.equal(areaLocation('/kundenportal', '#/event-reviews').page, 'not-found');
});

test('Eintrag zeigt Grund, Herkunft und Daten maskiert', () => {
  const html = reviewCard(item);
  assert.match(html, /Vertrag beendet[^]*Bitte &lt;prüfen&gt;[^]*p&lt;1&gt; · wirksam ab 2027-01-01 · erfasst am 2026-12-24 · Import/);
  assert.match(html, /data-id="4"/);
});

test('Liste nennt nicht angezeigte und nicht ausgewertete Ereignisse', () => {
  assert.match(reviewList({ reviews: [item], total: 3, pending: 2 }), /2 weitere[^]*ausgewertet: 2/);
  const empty = reviewList({ reviews: [], total: 0, pending: 0 });
  assert.match(empty, /Kein Ereignis/);
  assert.doesNotMatch(empty, /weitere|ausgewertet/);
});
