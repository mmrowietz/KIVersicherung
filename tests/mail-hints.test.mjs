import test from 'node:test';
import assert from 'node:assert/strict';
import { ownMail, staffMail } from '../webapp/shared/mail-hints.mjs';

const at = '2026-12-24T23:30:00+00:00';

test('Portal zeigt Einstellung und Gegenrichtung', () => {
  const on = ownMail({ enabled: true, email: '<b>a@example.invalid', note: 'Wir <i>schreiben' });
  assert.doesNotMatch(on, /<b>|<i>/);
  assert.match(on, /data-enabled="false">Hinweise abschalten/);
  const off = ownMail({ enabled: false, email: 'a@example.invalid', note: 'Per Post' });
  assert.doesNotMatch(off, /example/);
  assert.match(off, /data-enabled="true">Hinweise anschalten/);
});

test('Mitarbeitende sehen Voreinstellung, Änderungen und Versuche', () => {
  assert.match(staffMail({ enabled: true, default_on: true, changes: [], notices: [] }), /angeschaltet \(Voreinstellung\)[^]*Noch kein Hinweis[^]*data-mail="false"/);
  const html = staffMail({ enabled: false, default_on: true, notices: [{ occasion: 'message', outcome: 'failed', recorded_at: at }, { occasion: 'document', outcome: 'sent', recorded_at: at }],
    changes: [{ enabled: false, channel: 'internal', reason: '<u>Wunsch', recorded_by: '<s>bea', recorded_at: at }, { enabled: true, channel: 'portal', reason: null, recorded_by: 'ada', recorded_at: at }] });
  assert.doesNotMatch(html, /<u>|<s>|Voreinstellung/);
  assert.match(html, /abgeschaltet[^]*per Post[^]*erfasst von[^]*vom Kunden im Portal[^]*Neue Nachricht[^]*fehlgeschlagen[^]*Neues Schreiben[^]*übergeben \(simuliert\)[^]*data-mail="true"/);
});
