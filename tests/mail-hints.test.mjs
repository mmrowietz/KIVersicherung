import test from 'node:test';
import assert from 'node:assert/strict';
import { ownMail, staffMail } from '../webapp/shared/mail-hints.mjs';

const open = { address: { id: 'unconfirmed', label: 'Nicht bestätigt' }, code_open: false, code_hours: 24 };
const at = '2026-12-24T23:30:00+00:00';

test('Portal zeigt Einstellung und Gegenrichtung', () => {
  const on = ownMail({ ...open, enabled: true, email: '<b>a@example.invalid', note: 'Wir <i>schreiben' });
  assert.doesNotMatch(on, /<b>|<i>/);
  assert.match(on, /data-enabled="false">Hinweise abschalten/);
  const off = ownMail({ ...open, enabled: false, email: 'a@example.invalid', note: 'Per Post' });
  assert.match(off, /data-enabled="true">Hinweise anschalten/);
});

test('Mitarbeitende sehen Voreinstellung, Änderungen und Versuche', () => {
  assert.match(staffMail({ ...open, enabled: true, default_on: true, changes: [], notices: [] }), /angeschaltet \(Voreinstellung\)[^]*Noch kein Hinweis[^]*data-mail="false"/);
  const html = staffMail({ ...open, enabled: false, default_on: true, notices: [{ id: 'c', returned: 1, occasion: 'message', outcome: 'sent', recorded_at: at }, { occasion: 'message', outcome: 'failed', recorded_at: at }, { id: '<n1', returned: 0, occasion: 'document', outcome: 'sent', recorded_at: at }],
    changes: [{ enabled: false, channel: 'internal', reason: '<u>Wunsch', recorded_by: '<s>bea', recorded_at: at }, { enabled: true, channel: 'portal', reason: null, recorded_by: 'ada', recorded_at: at }] });
  assert.doesNotMatch(html, /<u>|<s>|Voreinstellung/);
  assert.match(html, /Nicht bestätigt[^]*abgeschaltet[^]*per Post[^]*erfasst von[^]*vom Kunden im Portal[^]*unzustellbar zurückgekommen[^]*Neue Nachricht[^]*fehlgeschlagen[^]*Neues Schreiben[^]*übergeben \(simuliert\)[^]*data-mail-return="&lt;n1"[^]*data-mail="true"/);
});

test('Portal führt vom Code zur bestätigten Adresse', () => {
  const mail = { ...open, enabled: true, email: '<i>a@example.invalid', note: '' };
  assert.match(ownMail(mail), /&lt;i&gt;a@example\.invalid ist noch nicht bestätigt[^]*per Post[^]*Code an diese Adresse senden/);
  assert.doesNotMatch(ownMail(mail), /data-code/);
  assert.match(ownMail({ ...mail, code_open: true }), /data-code[^]*gilt 24 Stunden[^]*Neuen Code senden/);
  assert.match(ownMail({ ...mail, address: { id: 'undeliverable' } }), /kam zurück[^]*andere Adresse/);
  const done = ownMail({ ...mail, address: { id: 'confirmed' } });
  assert.match(done, /ist bestätigt/);
  assert.doesNotMatch(done, /data-send|per Post/);
});
