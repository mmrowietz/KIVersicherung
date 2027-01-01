import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { qrMatrix, qrSvg } from '../webapp/shared/qr.mjs';
import { groupedSecret, isStaff } from '../webapp/shared/auth.mjs';
import { factorForm } from '../webapp/admin/accounts-view.mjs';

const digest = (text, mask) => createHash('sha256').update(qrMatrix(text, mask).map((row) => row.join('')).join('\n')).digest('hex').slice(0, 16);
const SECRET = 'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP';  // erfunden

test('QR-Codes entsprechen der Ausgabe des LaTeX-Pakets qrcode, Version 5 und 6', () => {
  assert.equal(digest(`otpauth://totp/KIVersicherung:lena?secret=${SECRET}_issuer=KIVersicherung`, 4), '0a239e0544855dfe');
  assert.equal(digest(`otpauth://totp/KIVersicherung:lena.mit.langem.namen.abc?secret=${SECRET}_issuer=KIVersicherung`, 3), '4be0d0715e23a05d');
});

test('ein zu langer Name ergibt keinen QR-Code, der Schlüssel bleibt lesbar', () => {
  assert.equal(qrSvg('x'.repeat(135)), '');
  assert.match(qrSvg('x'.repeat(134)), /^<svg /);
  assert.equal(groupedSecret('ABCDEFGH23'), 'ABCD EFGH 23');
});

test('nur Mitarbeitende brauchen den zweiten Faktor', () => {
  assert.equal(isStaff({ roles: ['customer'] }), false);
  assert.equal(isStaff({ roles: ['customer', 'internal'] }), true);
  assert.equal(factorForm({ needed: false }), '');
  assert.match(factorForm({ needed: true, activated_at: null }), /noch nicht eingerichtet/);
  const waiting = factorForm({ needed: true, activated_at: '2027-01-01T10:00', reset_requested_by: '<b>' });
  assert.match(waiting, /&lt;b&gt; wartet auf eine andere Person/);
  assert.match(waiting, /freigeben/);
});
