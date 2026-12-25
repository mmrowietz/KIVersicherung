import test from 'node:test';
import assert from 'node:assert/strict';
import { dayOf, today } from '../webapp/shared/dates.mjs';
import { statementList } from '../webapp/shared/claims.mjs';

/** Führt die Prüfung zu einem festen Zeitpunkt und in einer Zeitzone des Geräts aus. */
function at(stamp, zone, check) {
  const RealDate = globalThis.Date, previous = process.env.TZ;
  globalThis.Date = class extends RealDate {
    constructor(...values) { super(...(values.length ? values : [stamp])); }
  };
  process.env.TZ = zone;
  try { check(); } finally {
    globalThis.Date = RealDate;
    if (previous === undefined) delete process.env.TZ; else process.env.TZ = previous;
  }
}

test('Kurz nach Mitternacht gilt der deutsche Tag, in Winter- und Sommerzeit und auf jedem Gerät', () => {
  for (const zone of ['UTC', 'Europe/Berlin', 'America/New_York']) {
    at('2026-12-31T23:30:00Z', zone, () => assert.deepEqual([today(), today(14), today(-1)], ['2027-01-01', '2027-01-15', '2026-12-31']));
    at('2027-07-14T22:30:00Z', zone, () => assert.equal(today(), '2027-07-15'));
    at('2027-07-14T21:30:00Z', zone, () => assert.equal(today(), '2027-07-14'));
    at('2027-03-27T23:30:00Z', zone, () => assert.deepEqual([today(), today(1)], ['2027-03-28', '2027-03-29']));
  }
});

test('Zeitstempel erscheinen mit deutschem Tag, reine Datumsangaben bleiben', () => {
  assert.equal(dayOf('2026-12-31T23:30:00.123456+00:00'), '2027-01-01');
  assert.equal(dayOf('2027-07-14T22:30:00.123456+00:00'), '2027-07-15');
  assert.equal(dayOf('2027-07-14T21:59:59.999999+00:00'), '2027-07-14');
  assert.equal(dayOf('2027-01-01'), '2027-01-01');
  assert.match(statementList([{ kind: 'report', recorded_at: '2026-12-31T23:30:00+00:00', description: 'x' }]), /vom 2027-01-01/);
});
