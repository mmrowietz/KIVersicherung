/** Eigene Daten im Portal: zweiter Faktor, Auskunft, Ersuchen, Geburtsdatum und zweiter Datensatz. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { birthDatePreview, disclosureDocument, disclosureResult, duplicateOffer, privacySection } from '../webapp/customer-portal/own-data.mjs';
import { confirmationContent, confirming } from '../webapp/shared/second-factor.mjs';

const view = { mail: { available: true, address: 'a…@example.invalid', code_open: false, minutes: 10 }, letter: { available: true, available_from: null, code_open: false, days: 14 }, help: 'Weg ohne Portal' };
const disclosure = { created_at: '2026-12-29T10:00:00+00:00', notes: ['Die IBAN ist maskiert.'], in_review: [], information: { sections: [{ title: 'Wofür', text: ['Vertrag <b>'] }] },
  tables: [{ label: 'Kunden <i>', records: [{ id: '1', name: '<script>x</script>', leer: null, tief: { a: 1 } }] }], accounts: [{ username: 'ada' }], experiments: { objections: [] } };

test('Das Fenster nennt beide Wege und immer einen Weg ohne Portal', () => {
  const html = confirmationContent(view);
  assert.match(html, /a…@example\.invalid/);
  assert.match(html, /14 Tage/);
  assert.match(html, /Weg ohne Portal/);
  assert.doesNotMatch(html, /name="code"/);
  assert.match(confirmationContent({ ...view, mail: { ...view.mail, code_open: true } }), /Code aus der E-Mail <input name="code"/);
  const blocked = confirmationContent({ ...view, mail: { ...view.mail, available: false }, letter: { ...view.letter, available: false, available_from: '2027-01-20' } });
  assert.match(blocked, /20\. Januar 2027/);
  assert.doesNotMatch(blocked, /data-send/);
});

test('Nach der Bestätigung läuft dieselbe Anfrage noch einmal, andere Fehler bleiben', async () => {
  const calls = [];
  let confirmed = false;
  const send = async (...args) => {
    calls.push(args);
    if (!confirmed) throw Object.assign(new Error('Code nötig'), { confirmationRequired: true });
    return 'fertig';
  };
  assert.equal(await confirming(send, async () => { confirmed = true; })('/pfad', { a: 1 }), 'fertig');
  assert.deepEqual(calls, [['/pfad', { a: 1 }], ['/pfad', { a: 1 }]]);
  confirmed = false;
  await assert.rejects(confirming(send, async () => { throw new Error('Abgebrochen'); })('/pfad'), /Abgebrochen/);
  await assert.rejects(confirming(async () => { throw new Error('Anderer Fehler'); }, () => assert.fail('kein Fenster'))('/x'), /Anderer Fehler/);
});

test('Vor einem Ersuchen steht, ob der Zugang endet', () => {
  const grounds = [{ id: 'claims', label: 'Eigene Ansprüche' }];
  assert.match(privacySection({ immediate: true, grounds, requests: [] }), /Zugang zum Portal endet damit sofort/);
  const running = privacySection({ immediate: false, grounds, requests: [{ kind: 'erasure', outcome: 'referred', recorded_at: '2026-12-29T10:00:00+00:00' }] });
  assert.match(running, /entscheidet eine Person/);
  assert.match(running, /Löschung · bei einer Person/);
  assert.doesNotMatch(running, /type="checkbox"/);
});

test('Zurückgehaltene Texte werden genannt, die lesbare Fassung maskiert Inhalte', () => {
  assert.doesNotMatch(disclosureResult({ disclosure }), /fehlen noch/);
  assert.match(disclosureResult({ disclosure: { ...disclosure, in_review: [{ label: 'Mahnsperren', texts: 2 }] } }), /Mahnsperren \(2\)/);
  const page = disclosureDocument(disclosure);
  assert.doesNotMatch(page, /<script>|<i>|<b>|leer/);
  assert.match(page, /&lt;script&gt;/);
  assert.match(page, /\{&quot;a&quot;:1\}/);
});

test('Die Vorschau zum Geburtsdatum folgt dem Weg', () => {
  const show = (way, contracts = []) => birthDatePreview({ way, birth_date: '1990-05-01', contracts });
  assert.match(show('immediate'), /ändert Ihre Beiträge nicht/);
  assert.match(show('person'), /prüft eine Person/);
  assert.match(show('data_only'), /entscheidet eine Person/);
  const paid = show('proof', [{ policy_id: 'P<1', premium_before: '100.00', premium_after: '80.00', difference: '-20.00' }]);
  assert.match(paid, /P&lt;1: 100,00\s€ bisher, 80,00\s€ neu\. Wir schreiben Ihnen 20,00\s€ gut/);
  assert.match(paid, /type="file"/);
  assert.match(paid, /Ich stimme den neuen Beiträgen zu/);
  assert.match(show('proof', [{ policy_id: 'P', premium_before: '80.00', premium_after: '100.00', difference: '20.00' }]), /zahlen .* 20,00\s€ nach/);
});

test('Das Angebot zum zweiten Datensatz erscheint nur bei einem Treffer', () => {
  assert.equal(duplicateOffer({ offer: false, sent: false }), '');
  assert.match(duplicateOffer({ offer: true, sent: false }), /data-duplicate/);
  assert.doesNotMatch(duplicateOffer({ offer: true, sent: true }), /data-duplicate/);
});
