import test from 'node:test';
import assert from 'node:assert/strict';
import { applicationState, confirmationForm, customerQuestion, letterList, resultText, startQuestion, submissionText }
  from '../webapp/shared/application-confirmation.mjs';
import { personStep } from '../webapp/public-site/application.mjs';

test('Die Frage nach dem Kundenkonto ist nicht vorausgewählt', () => {
  assert.match(customerQuestion(), /required>\s*<option value="">Bitte auswählen/);
  assert.doesNotMatch(customerQuestion(), / selected/);
  assert.match(customerQuestion('yes'), /value="yes" selected/);
  assert.match(personStep({ terms: { postal_code: '10115' } }), /name="existing_customer"/);
});

test('Der Code wird nur im öffentlichen Auftritt verlangt', () => {
  assert.match(confirmationForm(true, { reference: '<a>', code: '"b' }), /value="&lt;a&gt;"[\s\S]*name="code" value="&quot;b"/);
  assert.doesNotMatch(confirmationForm(false), /name="code"|undefined/);
});

test('Vor der Zustimmung stehen Beginn und Beitrag', () => {
  assert.match(startQuestion({ effective_at: '2027-01-10', premium: '55.23', currency: 'EUR' }), /2027-01-10[\s\S]*55.23 EUR[\s\S]*data-step="start"/);
});

test('Jeder Ausgang hat einen Text', () => {
  assert.equal(resultText({ message: 'Danke' }), 'Danke');
  assert.match(resultText({ status: 'issued', effective_at: '2027-01-10' }), /beginnt am 2027-01-10/);
  assert.match(resultText({ status: 'rejected', reason: 'Vertragsgrenze' }), /abgelehnt. Vertragsgrenze/);
  assert.match(resultText({ status: 'accepted' }), /in Kürze/);
  assert.match(submissionText({ status: 'identity_review' }), /Identitätsnachweis/);
  assert.equal(submissionText({ status: 'rejected', reason: 'Grund' }), 'Grund');
  for (const status of ['accepted', 'issued', 'rejected', 'revoked', 'identity_review', 'start_confirmation', 'expired', 'legacy'])
    assert.notEqual(applicationState(status), status);
});

test('Schreiben werden als Text gezeigt', () => {
  assert.match(letterList([{ title: '<b>', content: '<x>', recorded_at: 'z' }]), /&lt;b&gt;[\s\S]*&lt;x&gt;/);
  assert.match(letterList([]), /Keine Schreiben/);
});

test('Nach der Prüfung des Codes liegt der Fokus auf der Überschrift, nicht auf der Zustimmung', () => {
  const html = startQuestion({ effective_at: '2027-02-01', premium: '50.00', currency: 'EUR' }, 2);
  assert.match(html, /^<h2 tabindex="-1">/);
  assert.equal(html.match(/tabindex/g).length, 1);
});
