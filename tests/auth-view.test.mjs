import test from 'node:test';
import assert from 'node:assert/strict';
import { hasRole } from '../webapp/shared/auth.mjs';
import { personnelSection } from '../webapp/admin/accounts-view.mjs';

test('public pages need no account, other areas need the matching role', () => {
  assert.equal(hasRole(null, 'public'), true);
  assert.equal(hasRole(null, 'internal'), false);
  assert.equal(hasRole({ roles: ['internal'] }, 'internal'), true);
  assert.equal(hasRole({ roles: ['internal'] }, 'technical'), false);
});

test('Personaldatei: offene Schritte und Klärfälle werden genannt und geschützt dargestellt', () => {
  const html = personnelSection([{ staff_number: 'P-1', username: '<x>', starts_on: '2027-01-01', left_on: null, open: 'clash' }]);
  assert.match(html, /Kundenkonto/);
  assert.match(html, /&lt;x&gt;/);
  assert.match(personnelSection([]), /Noch keine Einträge/);
});
