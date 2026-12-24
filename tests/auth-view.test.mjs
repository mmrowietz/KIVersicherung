import test from 'node:test';
import assert from 'node:assert/strict';
import { hasRole } from '../webapp/shared/auth.mjs';

test('public pages need no account, other areas need the matching role', () => {
  assert.equal(hasRole(null, 'public'), true);
  assert.equal(hasRole(null, 'internal'), false);
  assert.equal(hasRole({ roles: ['internal'] }, 'internal'), true);
  assert.equal(hasRole({ roles: ['internal'] }, 'technical'), false);
});
