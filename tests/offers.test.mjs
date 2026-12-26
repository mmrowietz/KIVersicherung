import test from 'node:test';
import assert from 'node:assert/strict';
import { offerCard, offerList } from '../webapp/internal-workspace/offers.mjs';
import { offerPage } from '../webapp/public-site/offers.mjs';
import { offerLink, personStep, savedOffer } from '../webapp/public-site/application.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const id = '630f244a-e872-44b0-b427-d34289c88d62';
const terms = { reference: id, status: 'open', status_label: 'Offen', effective_at: '2027-02-01', valid_until: '2027-01-23',
  payment_frequency: 'monthly', postal_code: '10115', age: 36, family: 'Couple', children: 1, version: 'demo-2', premium: '50.38',
  currency: 'EUR', contents: [{ title: 'Sach <b>', description: 'Schäden' }] };
const offer = { id, status: 'open', status_label: 'Offen', valid_until: '2027-01-23', effective_at: '2027-02-01', effective_until: null,
  payment_frequency: 'yearly', channel: 'internal', recorded_by: 'anna', application_id: null,
  inputs: { postal_code: '10115', age: 36, family: 'Single', children: 0 }, quote: { premium: '50.38', currency: 'EUR', version: 'demo-2' } };

test('Link eines Angebots führt im öffentlichen Auftritt auf seine Seite', () => {
  assert.deepEqual(areaLocation('/', offerLink(id)), { area: 'public', page: 'angebot', selection: [id] });
  assert.equal(areaLocation('/', '#/angebot/x').page, 'not-found');
});

test('Offenes Angebot zeigt Konditionen, Leistungen und fehlende Angaben', () => {
  const html = offerPage(terms);
  assert.match(html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' '), /Gültig bis einschließlich 23. Januar 2027\. 50,38 € im Jahr Beginn 1. Februar 2027 Zahlweise monatlich Postleitzahl 10115 Alter 36 Jahre Haushalt Paar, 1 Kind/);
  assert.match(html, /Sach &lt;b&gt;: Schäden/);
  const person = personStep({ terms, fromLink: true });
  assert.match(person, /name="last_name"/);
  assert.doesNotMatch(person, /name="(postal_code|birth_date|family)"|data-go/);
});

test('Angenommenes und abgelaufenes Angebot haben kein Formular', () => {
  for (const status of ['accepted', 'expired']) {
    assert.doesNotMatch(offerPage({ reference: id, status, status_label: status }), /<form|undefined/);
    assert.doesNotMatch(offerCard({ ...offer, status, application_id: 'a1' }), /<form/);
  }
});

test('Gespeichertes Angebot nennt Gültigkeit und Link', () => {
  assert.match(savedOffer(terms), new RegExp(`23. Januar 2027[^]*#/angebot/${id}`));
});

test('Interne Liste nennt Herkunft und ältere Angebote', () => {
  assert.match(offerCard(offer), /gültig bis 2027-01-23 · erstellt von anna[^]*data-action="accept"/);
  assert.match(offerCard({ ...offer, channel: 'public' }), /öffentlicher Auftritt/);
  assert.match(offerList({ offers: [offer], total: 3 }), /2 ältere/);
  assert.match(offerList({ offers: [], total: 0 }), /Noch keine Angebote/);
});
