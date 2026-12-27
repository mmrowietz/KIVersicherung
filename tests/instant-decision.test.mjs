import test from 'node:test';
import assert from 'node:assert/strict';
import { claimChoice, claimChoiceBody, claimConsentText, ownSetting, reportChoice, reportChoiceBody, staffConsent } from '../webapp/shared/instant-decision.mjs';

const notice = { version: 'v1', summary: ['Freiwillig <x>', 'Noch nicht in Betrieb'], details: ['Einzelheit'] };
const off = { granted: false, outdated: false, since: null, notice }, on = { ...off, granted: true, since: '2027-01-02T10:00:00+00:00' };
const form = (values) => new Map(Object.entries(values));

test('Einstellung und Auswahl sind aus, der Hinweistext steht sichtbar daneben', () => {
  for (const html of [ownSetting(off), reportChoice(off)]) {
    assert.doesNotMatch(html, / checked/);
    assert.match(html, /consent-notice[^>]*><p>Freiwillig &lt;x&gt;<\/p><p>Noch nicht in Betrieb/);
    assert.match(html, /popover role="note"[^]*Einzelheit/);
  }
  assert.match(ownSetting(on), / checked/);
  assert.match(ownSetting({ ...off, outdated: true }), /gilt deshalb nicht mehr/);
});

test('Mit eingeschalteter Einstellung lässt sich ein Schaden ausnehmen', () => {
  assert.match(reportChoice(on), /name="instant_exclude"/);
  assert.doesNotMatch(reportChoice(on), / checked|name="instant_decision"/);
  assert.equal(reportChoice(null), '');
});

test('Die Meldung sendet nur eine bewusste Wahl als Einwilligung', () => {
  assert.deepEqual(reportChoiceBody(form({ notice_version: 'v1' })), { instant_decision: false });
  assert.deepEqual(reportChoiceBody(form({ notice_version: 'v1', instant_decision: 'on' })), { instant_decision: true, notice_version: 'v1' });
  assert.deepEqual(reportChoiceBody(form({ instant_exclude: 'on' })), { instant_decision: false });
  assert.deepEqual(reportChoiceBody(form({})), {});
});

test('Am Schaden ist der Widerruf immer möglich, die Einwilligung nur bei offenen Schäden', () => {
  const claim = (granted, available) => ({ instant_decision: { granted, available, outdated: false, since: on.since } });
  assert.match(claimChoice(claim(true, false), off), /zurücknehmen/);
  assert.match(claimChoice(claim(false, true), off), /Für diesen Schaden einwilligen/);
  assert.equal(claimChoice(claim(false, false), off), '');
  assert.equal(claimChoice({}, off), '');
  assert.deepEqual(claimChoiceBody('instant-decision/grant', off), { granted: true, notice_version: 'v1' });
  assert.deepEqual(claimChoiceBody('instant-decision/withdraw', off), { granted: false });
});

test('Mitarbeitende sehen den Stand und können nur widerrufen', () => {
  assert.match(claimConsentText({ granted: true, since: on.since }), /wie bisher/);
  const change = { recorded_at: on.since, granted: false, claim_number: 'SCH-1', channel: 'internal', recorded_by: 'anna', reason: '<Anruf>' };
  const html = staffConsent({ granted: false, claims: 1, changes: [change] });
  assert.match(html, /SCH-1 · erfasst von anna: &lt;Anruf&gt;/);
  assert.match(html, /Widerruf erfassen/);
  assert.doesNotMatch(staffConsent({ granted: false, claims: 0, changes: [] }), /<form/);
});

test('Beim Senden ist der Absendeknopf gesperrt, nicht ein anderer Knopf im Formular', async () => {
  const { handleForms } = await import('../webapp/shared/claims.mjs');
  let listener, asked;
  const button = {};
  const form = { dataset: { claim: 'x' }, querySelector: (selector) => { asked = selector; return button; } };
  handleForms({ addEventListener: (_, call) => { listener = call; } }, {}, () => assert.equal(button.disabled, true));
  const original = globalThis.FormData;
  globalThis.FormData = class {};
  try { await listener({ target: { closest: () => form }, preventDefault() {} }); } finally { globalThis.FormData = original; }
  assert.equal(asked, '[type="submit"], button:not([type])');
  assert.equal(button.disabled, false);
});
