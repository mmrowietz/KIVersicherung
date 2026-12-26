import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { accessOverview, accountForm, codeForm, requestForm } from '../webapp/shared/portal-access.mjs';

const source = (name) => readFileSync(new URL('../webapp/' + name, import.meta.url), 'utf8');

test('Zugang ist auf der öffentlichen Seite und bei der Anmeldung erreichbar', () => {
  assert.match(source('public-site/navigation.mjs'), /\['zugang', 'Zugang einrichten'/);
  assert.match(source('shared/auth.mjs'), /href="\/#\/zugang"/);
  assert.match(source('customer-portal/index.mjs'), /mountContractLink/);
});

test('Formulare fragen nur, was der Ablauf braucht, und maskieren Eingaben', () => {
  assert.match(codeForm({ contract_number: '"><b>' }), /value="&quot;&gt;&lt;b&gt;"/);
  assert.doesNotMatch(codeForm(), /last_name|password/);
  assert.doesNotMatch(requestForm(), /name="code"/);
});

test('Neues Konto wählt einen Namen, ein vorhandenes behält ihn', () => {
  assert.match(accountForm({ account: 'new', usernames: [] }), /<input name="username"/);
  const html = accountForm({ account: 'existing', usernames: ['ada<'] });
  assert.match(html, /<option>ada&lt;<\/option>/);
  assert.match(html, /Anmeldungen enden/);
  assert.match(html, /autocomplete="new-password" minlength="12"/);
});

test('Interne Übersicht nennt Stand und Ergebnis', () => {
  const view = { account: 'none', locked: false, letters: [{ title: 'Ihr <Zugang>', content: 'Code: (nur im Schreiben)' }],
    orders: [{ recorded_at: '2030-01-02T10:00:00', occasion: 'contract', outcome: 'sent', code: { state: 'open', expires_on: '2030-02-01' } },
      { recorded_at: '2030-01-01T10:00:00', occasion: 'request', outcome: null, code: null }] };
  const html = accessOverview(view);
  assert.match(html, /kein Konto/);
  assert.match(html, /Code gültig bis 2030-02-01/);
  assert.match(html, /Versand offen/);
  assert.match(html, /Ihr &lt;Zugang&gt;/);
  assert.match(accessOverview({ account: 'own', locked: true, orders: [], letters: [] }), /Portalzugang gesperrt[^]*Keine Einladungen/);
});
