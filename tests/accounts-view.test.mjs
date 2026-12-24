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
