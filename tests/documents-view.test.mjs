import test from 'node:test';
import assert from 'node:assert/strict';
import { documentButtons, fileName, loadPdf } from '../webapp/documents-view.mjs';

test('Je Dokument gibt es eine maskierte Schaltfläche', () => {
  const html = documentButtons([{ id: 'd1', title: 'Schein <b>', recorded_at: '2026-12-24T10:00:00+00:00' }]);
  assert.match(html, /data-pdf="d1">2026-12-24 · Schein &lt;b&gt;/);
  assert.equal(documentButtons([]), '');
});

test('Dateiname kommt nur in unbedenklicher Form vom Server', () => {
  assert.equal(fileName('attachment; filename="invoice-2026-12-24-ab.pdf"'), 'invoice-2026-12-24-ab.pdf');
  for (const value of [null, '', 'attachment; filename="../x.pdf"']) assert.equal(fileName(value), 'dokument.pdf');
});

test('Meldungen des Servers bleiben lesbar', async (t) => {
  const answer = (body, status, headers) => t.mock.method(globalThis, 'fetch', async () => new Response(body, { status, headers }));
  answer('%PDF', 200, { 'Content-Disposition': 'attachment; filename="a.pdf"' });
  const file = await loadPdf('/x');
  assert.deepEqual([file.name, await file.blob.text()], ['a.pdf', '%PDF']);
  answer(JSON.stringify({ error: 'Paket fehlt' }), 503);
  await assert.rejects(loadPdf('/x'), /Paket fehlt/);
  answer('kaputt', 500);
  await assert.rejects(loadPdf('/x'), /nicht geladen/);
});
