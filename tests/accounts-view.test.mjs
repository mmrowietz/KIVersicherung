import test from 'node:test';
import assert from 'node:assert/strict';
import { accountCard } from '../webapp/admin/accounts-view.mjs';
import { areaLocation } from '../webapp/shared/areas.mjs';
import { hasRole } from '../webapp/shared/auth.mjs';

test('Kontenverwaltung ist ein eigener Bereich nur für admin', () => {
  assert.deepEqual(areaLocation('/verwaltung'), { area: 'admin', page: 'accounts' });
  assert.equal(hasRole({ roles: ['internal', 'technical'] }, 'admin'), false);
  assert.equal(hasRole({ roles: ['admin'] }, 'admin'), true);
});

test('Kontokarte maskiert Eingaben und zeigt den Sperrstatus', () => {
  const html = accountCard({ username: '<b>x</b>', roles: 'internal', disabled_at: '2026-01-01' },
    [{ id: 'k1', name: '<i>Kunde</i>' }]);
  assert.ok(!html.includes('<b>x') && !html.includes('<i>Kunde'));
  assert.ok(html.includes('Gesperrt') && html.includes('accounts/enable'));
});

test('besondere Rechte zeigen Stand und die passende Handlung', () => {
  const html = accountCard({ username: 'x', roles: 'admin,legal', rights: {
    admin: { state: 'valid', expires_on: '2028-01-01', requested_by: null }, legal: { state: 'pending', expires_on: null, requested_by: '<y>' } } }, []);
  assert.match(html, /gültig bis 2028-01-01/);
  assert.match(html, /Verlängern/);
  assert.match(html, /Antrag von &lt;y&gt;/);
  assert.match(html, /Antrag freigeben/);
});
