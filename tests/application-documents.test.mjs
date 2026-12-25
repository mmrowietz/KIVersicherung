import test from 'node:test';
import assert from 'node:assert/strict';
import { consentsOf, documentsStep } from '../webapp/shared/application-documents.mjs';

const documents = { reference: 'u-1', content: 'Bedingungen <b>', early_start: true, withdrawal_until: '2030-01-20', premium: '50.00', currency: 'EUR', effective_at: '2030-01-02' };

test('Unterlagen stehen vor dem Absenden, sind speicherbar und maskiert', () => {
  const html = documentsStep(documents);
  assert.match(html, /Bedingungen &lt;b&gt;/);
  assert.match(html, /download="unterlagen-u-1\.txt"/);
  assert.match(html, /name="received" required/);
  assert.ok(html.indexOf('Bedingungen &lt;b&gt;') < html.indexOf('<button class="primary-button">'));
});

test('Zustimmung zum frühen Beginn ist gesondert und nie vorausgewählt', () => {
  const html = documentsStep(documents);
  assert.match(html, /name="early_start" required/);
  assert.doesNotMatch(html, / checked/);
  assert.match(html, /nach dem 2030-01-20/);
  assert.doesNotMatch(documentsStep({ ...documents, early_start: false }), /early_start/);
});

test('Zustimmungen nennen die gezeigten Unterlagen', () => {
  const form = new FormData();
  form.set('received', 'on');
  assert.deepEqual(consentsOf(documents, form), { information: 'u-1', received: true, early_start: false });
});
