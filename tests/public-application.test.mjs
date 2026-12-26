import test from 'node:test';
import assert from 'node:assert/strict';
import { STEPS, personStep, premiumStep, resultStep, riskForm } from '../webapp/public-site/application.mjs';
import { choices, entryPage, homePage, missingCode, openProducts } from '../webapp/public-site/entry.mjs';
import { progress } from '../webapp/public-site/progress.mjs';
import { documentsStep } from '../webapp/shared/application-documents.mjs';

const terms = { inputs: { postal_code: '10115', birth_date: '1990-05-01', family: 'Couple', children: 0 }, effective_at: '2027-02-01', payment_frequency: 'monthly' };
const quote = { premium: '50.38', currency: 'EUR' };
const version = (name, from, values = {}) => ({ version: name, valid_from: from, valid_until: null, new_business: true, ...values });
const lines = (...versions) => [{ id: 'privat', name: 'Privat', products: [{ id: 'phv-demo', name: 'Haftpflicht', versions }] }];
const text = (html) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('Startseite und Einstieg bieten beide Wege an', () => {
  assert.match(homePage(), /href="#\/antrag">Neuen Antrag stellen[^]*href="#\/nachweis">Antrag bestätigen/);
  assert.match(entryPage([{ name: 'Haftpflicht', href: '#/antrag/a/b/c' }]), /href="#\/antrag\/a\/b\/c">Beitrag berechnen[^]*href="#\/nachweis">Antrag bestätigen/);
  assert.match(choices([], 'entry'), /kein Neuantrag möglich[^]*#\/nachweis/);
});

test('Der Einstieg führt zur neuesten Version im Neugeschäft', () => {
  const found = openProducts(lines(version('demo-2', '2026-01-01'), version('demo-10', '2026-01-01'), version('demo-11', '2030-01-01'),
    version('demo-12', '2026-05-01', { new_business: false }), version('demo-13', '2026-06-01', { valid_until: '2026-07-01' })), '2026-12-26');
  assert.deepEqual(found, [{ name: 'Haftpflicht', href: '#/antrag/privat/phv-demo/demo-10' }]);
  assert.deepEqual(openProducts([{ id: 'x', products: [{ id: 'fremd', versions: [version('1', '2020-01-01')] }] }]), []);
});

test('Tarifangaben stehen nur im ersten Schritt und bleiben beim Ändern erhalten', () => {
  const form = riskForm(terms);
  assert.match(form, /name="postal_code"[^>]*value="10115"[^]*value="1990-05-01"[^]*value="Couple" selected[^]*value="2027-02-01"[^]*value="monthly" selected/);
  assert.doesNotMatch(personStep({ terms }), /name="(postal_code|birth_date|family|children|effective_at|payment_frequency)"/);
  assert.match(personStep({ terms }), /10115/);
  assert.match(personStep({ terms, customer: { last_name: '"><b>', existing: 'no' } }), /name="last_name" value="&quot;&gt;&lt;b&gt;"[^]*value="no" selected/);
});

test('Der Beitrag nennt seine Grundlage und bietet ein Angebot nur mit Regel an', () => {
  const html = premiumStep({ quote, terms, offers: 14 });
  assert.match(text(html), /50,38 € im Jahr[^]*1. Februar 2027[^]*1. Mai 1990[^]*Paar, keine Kinder[^]*Ein Angebot gilt 14 Tage/);
  assert.match(html, /data-save/);
  assert.doesNotMatch(premiumStep({ quote, terms, offers: null }), /data-save|Ein Angebot gilt/);
  const saved = premiumStep({ quote, terms, offers: 14, offer: { reference: 'r-1', valid_until: '2027-01-09' } });
  assert.match(saved, /9. Januar 2027[^]*#\/angebot\/r-1/);
  assert.doesNotMatch(saved, /data-save/);
});

test('Ergebnis und Schrittanzeige sind lesbar und maskiert', () => {
  assert.match(resultStep({ reference: '<x>', message: 'Danke' }), /&lt;x&gt;[^]*Danke/);
  const steps = progress(STEPS, 2);
  assert.equal(steps.match(/aria-current="step"/g).length, 1);
  assert.equal(steps.match(/\(erledigt\)/g).length, 2);
});

test('Ohne Code erfährt der Kunde, was geschieht', () => {
  assert.match(text(missingCode), /per Post[^]*endet der Antrag ohne Ihre Bestätigung[^]*kein Versicherungsschutz[^]*Kundenportal/);
});

test('Pflichttexte der Zustimmung entsprechen der Vorlage', () => {
  const html = text(documentsStep({ reference: 'u', content: 'INHALT', early_start: true, withdrawal_until: '2030-01-20', premium: '50.00', currency: 'EUR', effective_at: '2030-01-02' }));
  for (const wording of [
    'Bitte lesen und speichern Sie die Unterlagen, bevor Sie den Antrag absenden. Beginn 2030-01-02, Beitrag 50.00 EUR im Jahr.',
    'Ich habe Produktinformationsblatt, Bedingungen, Vertragsinformationen und Widerrufsbelehrung erhalten.',
    'Ich stimme ausdrücklich zu, dass der Versicherungsschutz vor dem Ende der Widerrufsfrist beginnt. Widerrufe ich, behält der Versicherer den Beitrag bis zum Tag meines Widerrufs.',
    'Möchten Sie nicht zustimmen, wählen Sie einen Beginn nach dem 2030-01-20.']) assert.ok(html.includes(wording), wording);
});
