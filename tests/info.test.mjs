/** Hinweise hinter dem „i“: vollständiger Katalog, nur bekannte Schlüssel, ein Hinweis je Seite. */
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { PAGES, TERMS, info, infoButton, pageKey } from '../webapp/shared/info.mjs';
import { internalLinks } from '../webapp/internal-workspace/navigation.mjs';
import { technicalLinks } from '../webapp/technical-workspace/index.mjs';
import { publicLinks } from '../webapp/public-site/navigation.mjs';
import { customerLinks } from '../webapp/customer-portal/navigation.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';

const root = new URL('../webapp/', import.meta.url);
const sources = readdirSync(root, { recursive: true }).filter((name) => /\.(mjs|js)$/.test(name)).map((name) => readFileSync(new URL(name, root), 'utf8')).join('\n');

test('Jeder Hinweis hat Titel und Text, jeder Begriff wird verwendet und jeder verwendete steht im Katalog', () => {
  for (const [key, [title, ...lines]] of Object.entries({ ...TERMS, ...PAGES })) assert.ok(title && lines.length && lines.every(Boolean), key);
  const used = new Set([...sources.matchAll(/\binfo\('([\w.]+)'\)/g)].map((found) => found[1]));
  assert.deepEqual([...used].sort(), Object.keys(TERMS).sort());
  assert.throws(() => info('fehlt'), /fehlt/);
});

test('Jede Seite der Menüs hat einen Hinweis', () => {
  const missing = [];
  for (const [path, links] of [['/', publicLinks.filter(([id]) => id !== 'start')], ['/kundenportal', customerLinks], ['/intern', internalLinks], ['/technik', technicalLinks]])
    for (const [id] of links) { const key = pageKey(areaLocation(path, `#/${id}`)); if (!PAGES[key]) missing.push(key); }
  assert.deepEqual(missing, []);
});

test('Der Knopf ist beschriftet, verweist auf seinen Text und maskiert Inhalte', () => {
  const [first, second] = [infoButton('A & B', ['<b>']), infoButton('A', ['x'])];
  const id = first.match(/popovertarget="([\w-]+)"/)[1];
  assert.match(first, new RegExp(`id="${id}" popover`));
  assert.match(first, /aria-label="Hinweis: A &amp; B"/);
  assert.match(first, /&lt;b&gt;/);
  assert.ok(!second.includes(`"${id}"`));
});
