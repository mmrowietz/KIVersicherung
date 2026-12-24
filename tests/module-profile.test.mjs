import test from 'node:test';
import assert from 'node:assert/strict';
import { moduleProfileView } from '../webapp/technical-workspace/module-profile.mjs';

test('zeigt Prozesse, Eigenschaften und Rollen mit ihrem Stand', () => {
  const html = moduleProfileView({
    processes: [{ id: 'policy-issuance', title: 'Abschluss', steps: [{ title: 'Prüfen' }] }],
    objects: [{ name: 'Police', state: 'implemented', properties: [{ name: 'id', description: 'Kennung' }] }],
    restrictions: [{ role: 'Kunde', state: 'proposed', description: 'Eigene Daten' }],
  });
  for (const text of ['/technik#/processes/policy-issuance', 'Prüfen', 'Police', 'Kennung', 'Kunde', 'Vorschlag'])
    assert.ok(html.includes(text));
});

test('zeigt fehlende Zuordnung und maskiert Texte', () => {
  const html = moduleProfileView({ objects: [{ name: '<Objekt>', state: 'proposed', properties: [] }] });
  assert.ok(html.includes('Kein Prozess'));
  assert.ok(html.includes('&lt;Objekt&gt;'));
});
