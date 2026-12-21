import test from 'node:test';
import assert from 'node:assert/strict';
import { reasonSelect } from '../webapp/termination-reasons.mjs';

test('Gründe werden je Produkt und Vorgangsart zur Auswahl angeboten', () => {
  const product = { termination_reasons: {
    cancellation: [{ code: 'replacement_contract', label: 'Ersatzvertrag' }],
    withdrawal: [{ code: 'duplicate_application', label: 'Doppelter Antrag' }]
  } };
  assert.match(reasonSelect(product, 'cancellation'), /value="replacement_contract"/);
  assert.doesNotMatch(reasonSelect(product, 'cancellation'), /duplicate_application/);
  assert.match(reasonSelect(product, 'withdrawal'), /value="duplicate_application"/);
  assert.doesNotMatch(reasonSelect(undefined, 'withdrawal'), /replacement_contract/);
});
