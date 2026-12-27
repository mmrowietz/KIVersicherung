import test from 'node:test';
import assert from 'node:assert/strict';
import { changedRates, orderSection, rateSection, startSection, statusSection } from '../webapp/internal-workspace/legal-updates.mjs';
import { momentOf } from '../webapp/shared/dates.mjs';

const feed = (id, values = {}) => ({ id, label: `Quelle <${id}>`, provider: 'Amt', state: { code: 'ok', label: 'Aktuell' }, last: null, completed_at: null, activity: null, ran_today: false, ...values });

test('nur die Rolle legal sieht den Start, laufende Quellen sind gesperrt', () => {
  const feeds = [feed('ris', { activity: 'running' }), feed('eu')];
  assert.equal(startSection({ feeds, can_start: false }), '');
  const section = startSection({ feeds, can_start: true });
  assert.match(section, /value="ris" disabled>[^]*Quelle &lt;ris&gt;[^]*value="eu">/);
  assert.doesNotMatch(section, /Dokumente offen/);
  assert.match(statusSection({ feeds, automatic: true }), /Läuft gerade/);
});

test('weist auf Quellen hin, die heute schon Dokumente offen ließen', () => {
  const last = { open_documents: 145, found: 152 };
  assert.match(startSection({ feeds: [feed('eiopa', { last, ran_today: true })], can_start: true }), /145 Dokumente offen/);
  assert.doesNotMatch(startSection({ feeds: [feed('eiopa', { last, ran_today: false })], can_start: true }), /145/);
});

test('Aufträge nennen Person, Zeit in Deutschland und Ergebnis', () => {
  assert.equal(orderSection([]), '');
  const section = orderSection([{ id: 1, actor: 'lena <b>', recorded_at: '2026-12-26T23:30:00.000000+00:00', feeds: [
    { id: 'eiopa', label: 'EIOPA', state: { code: 'partial', label: 'Unvollständig' }, result: 'partial', added: 3, changed: 0, open_documents: 142 },
    { id: 'ris', label: 'Gerichte', state: { code: 'interrupted', label: 'Abgebrochen' }, result: null }] }]);
  assert.match(section, /2026-12-27, 00:30 Uhr[^]*lena &lt;b&gt;[^]*EIOPA: Unvollständig, 3 neu, 0 geändert, 142 offen<br>Gerichte: Abgebrochen</);
  assert.equal(momentOf('2026-07-01T10:05:00+00:00'), '2026-07-01, 12:05 Uhr');
});

test('Abfrageraten sieht und ändert nur die Rolle legal', () => {
  const feeds = [feed('eiopa', { rate: { per_minute: 3, default: 1, max: 6 } })];
  assert.equal(rateSection({ feeds, can_start: false }), '');
  const section = rateSection({ feeds, can_start: true, rate_changes: [{ label: 'EIOPA', per_minute: 3, actor: 'lena <b>', recorded_at: '2026-12-26T10:00:00+00:00' }] });
  assert.match(section, /name="eiopa" min="1" max="6"[^]*value="3"[^]*<td>1<\/td><td>6<\/td>[^]*lena &lt;b&gt;/);
  assert.doesNotMatch(rateSection({ feeds, can_start: true }), /Letzte Änderungen/);
});

test('gesendet werden nur geänderte Raten', () => {
  const input = (name, value, defaultValue) => ({ name, value, defaultValue });
  assert.deepEqual(changedRates([input('ris', '400', '400'), input('eiopa', '2', '1')]), { eiopa: 2 });
});
