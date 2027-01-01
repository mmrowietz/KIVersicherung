/** Jedes Bedienelement der Kundensicht trägt einen katalogisierten Schlüssel. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { ELEMENTS } from '../webapp/shared/elements.mjs';
import { publicLinks } from '../webapp/public-site/navigation.mjs';
import { customerLinks } from '../webapp/customer-portal/navigation.mjs';

const root = new URL('../webapp/', import.meta.url);
const read = (name) => readFileSync(new URL(name, root), 'utf8');
const folder = (name) => readdirSync(new URL(name, root)).map((file) => name + file);
// Ganze Dateien der Kundensicht. Gemeinsame Dateien mit internen Teilen stehen mit den Formularen, die nur Mitarbeitende sehen, in INTERNAL.
const FILES = ['index.html', ...folder('public-site/'), ...folder('customer-portal/'), 'policies-view.mjs', 'tariff-change.mjs', 'documents-view.mjs', 'payment-terms.mjs',
  ...['claims', 'disputes', 'mailbox', 'mail-hints', 'withdrawal', 'portal-access', 'application-confirmation', 'application-documents', 'auth', 'offers', 'product-catalog-view', 'conditions', 'claim-dialogue', 'experiments', 'info', 'instant-decision', 'second-factor', 'transfer', 'disclosure'].map((name) => `shared/${name}.mjs`)];
const INTERNAL = [/data-mail="\$\{!enabled\}"/, /data-mail-return=/, /data-consent-withdrawal/, /data-staff-form/, /id="(?:scrim|menu-button|logout|change-password)"/];
const keys = ELEMENTS.map(([key]) => key);

test('Schlüssel sind eindeutig, einheitlich benannt und eingestuft', () => {
  assert.equal(new Set(keys).size, keys.length);
  for (const [key, protection, label] of ELEMENTS) {
    assert.match(key, /^(?:public|portal)\.[a-z]+\.[a-z_]+$/);
    assert.ok(['fixed', 'rights', 'open'].includes(protection) && label, key);
  }
});

test('Jeder Schlüssel wird genau einmal vergeben und jeder vergebene steht im Katalog', () => {
  const used = [...FILES.flatMap((file) => [...read(file).matchAll(/data-element="([\w.]+)"/g)].map((found) => found[1])),
    ...[...read('public-site/entry.mjs').matchAll(/'(public\.home\.confirm|public\.application\.confirm)'/g)].map((found) => found[1]),
    ...publicLinks.map(([id]) => `public.nav.${id}`), ...customerLinks.map(([id]) => `portal.nav.${id}`)];
  assert.deepEqual([...used].sort(), [...keys].sort());
});

test('Kein Formular und kein eigenständiger Knopf der Kundensicht bleibt ohne Schlüssel', () => {
  for (const file of FILES) {
    for (const [tag] of read(file).matchAll(/<form\b[^>]*>|<button type="button"[^>]*>|<a class="(?:primary|secondary|hero)-button"[^>]*>/g))
      if (!INTERNAL.some((rule) => rule.test(tag))) assert.match(tag, /data-element=/, `${file}: ${tag}`);
  }
});
