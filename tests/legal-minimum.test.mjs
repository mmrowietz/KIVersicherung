import test from 'node:test';
import assert from 'node:assert/strict';
import { legalMinimumTable } from '../webapp/technical-workspace/product-catalog.mjs';

test('zeigt Produktregel, gesetzliche Grenze, Vorschrift und offene Punkte', () => {
  const html = legalMinimumTable({ version: 'v1', as_of: '2026-12-25',
    checks: [{ label: 'Widerrufsfrist', actual: '30 Tage', required: 'mindestens 14 Tage', provision: '§ 8 <Abs. 1>' }],
    open: [{ label: 'Kündigung nach Schaden', provision: '§ 111 VVG', note: 'Noch nicht umgesetzt.' }] });
  for (const text of ['Widerrufsfrist', '30 Tage', 'mindestens 14 Tage', '§ 8 &lt;Abs. 1&gt;', 'Offen: Kündigung nach Schaden', 'Nicht juristisch geprüft']) {
    assert.ok(html.includes(text), text);
  }
});
