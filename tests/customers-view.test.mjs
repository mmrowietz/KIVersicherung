import test from 'node:test';
import assert from 'node:assert/strict';
import { birthDateSection } from '../webapp/customers-view.mjs';

test('Ein vorhandenes Geburtsdatum lässt sich berichtigen', () => {
  const html = birthDateSection({ id: '<k1>', birth_date: '1980-06-01' });
  assert.match(html, /Geburtsdatum: 1980-06-01/);
  assert.match(html, /Geburtsdatum berichtigen/);
  assert.match(html, /data-birth-date="&lt;k1&gt;"/);
  assert.match(html, /name="reason" required/);
});

test('Ein fehlendes Geburtsdatum ist als fehlend erkennbar', () => {
  const html = birthDateSection({ id: 'k1', birth_date: null });
  assert.match(html, /Geburtsdatum: fehlt/);
  assert.match(html, /Geburtsdatum ergänzen/);
  assert.match(html, /value=""/);
});
