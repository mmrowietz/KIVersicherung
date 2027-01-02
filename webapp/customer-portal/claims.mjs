/** Eigene Schäden im Kundenportal: melden, ergänzen und den Stand einsehen. */
import { claimHeading, escapeHtml, handleForms, handleItems, itemBodies, itemForm, itemList, outcomeText, reportBody, reportForm, request, statementList, supplementForm } from '../shared/claims.mjs';
import { coverageCheckText, dialogueBody, dialogueSection, showDialogue } from '../shared/claim-dialogue.mjs';
import { dayOf } from '../shared/dates.mjs';
import { experience } from '../shared/experiments.mjs';
import { info } from '../shared/info.mjs';
import { claimChoice, claimChoiceBody, loadConsent, reportChoice, reportChoiceBody } from '../shared/instant-decision.mjs';
import { fileSection, upload, uploadMessage } from '../shared/mailbox.mjs';
import { demandBody, demandSection } from './claim-demand.mjs';
import { partyBody, partySection } from './claim-parties.mjs';
import { proceedingList } from './disputes.mjs';

const BASE = '/api/customer/claims';

/** Eine Klage muss sofort zum Versicherer, sonst laufen Fristen ab. */
function defenceNote(claim) {
  const running = claim.in_defence ? '<p><strong>Wir verteidigen Sie gegen die Klage.</strong> Laden Sie jedes Schreiben des Gerichts noch am selben Tag hier hoch und stimmen Sie sich mit uns ab, bevor Sie zahlen oder etwas anerkennen.</p>' : '';
  return running || !claim.statements ? running : '<p class="scope-note">Haben Sie eine Klage, einen Mahnbescheid oder ein Anwaltsschreiben zu diesem Schaden erhalten? Laden Sie es sofort hier hoch. Gerichte setzen kurze Fristen.</p>';
}

export function policyChoice(policies) {
  return `<label>Vertrag <select name="policy_id" required>${policies.map((policy) =>
    `<option value="${escapeHtml(policy.id)}">${escapeHtml(`${policy.id}, seit ${policy.effective_at}`)}</option>`).join('')}</select></label>`;
}

/** Der Abgleich läuft für jeden Schaden. Deshalb steht der Hinweis auch ohne bestätigte Forderung hier (Art. 13 DSGVO). */
const comparisonNote = (claim) => claim.demand?.comparison ? `<p data-element="portal.claim.comparison_notice" class="scope-note">${escapeHtml(claim.demand.comparison)}</p>` : '';

function promiseNote(claim) {
  if (!claim.items.some((item) => item.outcome === 'insured' && !item.decision)) return '';
  return `<p>${claim.items.some((item) => item.decision) ? 'Zu Teilschäden ohne Entscheidung gibt es' : 'Es gibt'} noch keine Zusage einer Leistung.</p>`;
}

/** Der Anspruch besteht einen Monat nach der Anzeige, siehe § 14 Abs. 2 VVG. */
export function advanceSection(claim) {
  const { advance } = claim;
  if (!advance?.from) return '';
  if (advance.request) return `<p>Sie haben am ${escapeHtml(dayOf(advance.request.recorded_at))} einen Abschlag verlangt. Wir prüfen das und antworten Ihnen schriftlich.</p>`;
  if (!advance.possible) return `<p>Dauert die Prüfung länger als einen Monat, können Sie ab dem ${escapeHtml(advance.from)} einen Abschlag verlangen.</p>`;
  return `<form data-element="portal.claim.advance_form" class="application-form" data-claim="advance-request">
    <p>Die Prüfung dauert länger als einen Monat. Sie können einen Abschlag in Höhe des Betrags verlangen, den wir voraussichtlich mindestens zahlen müssen.</p>
    <button class="primary-button">Abschlag verlangen</button></form>`;
}

const checked = (item) => { const text = coverageCheckText(item); return (text ? `<br>${escapeHtml(text)}` : '') + dialogueSection(item); };

/** Der Link steht in jeder Variante. */
const objection = (variant) => `<p data-objection>Nicht einverstanden? <a href="#/disputes">Einspruch einlegen</a></p>${variant === 'button'
  ? '<p data-objection><a class="secondary-button" data-element="portal.dispute.file_button" href="#/disputes">Einspruch erheben</a></p>' : ''}`;

export function ownClaim(claim, kinds = [], variant = 'standard', consent = null) {
  return `<article class="application-card" data-id="${escapeHtml(claim.id)}"><h3>${escapeHtml(claimHeading(claim))}</h3>
    <p>${escapeHtml(`Gemeldet am ${dayOf(claim.recorded_at)} · Police ${claim.policy_id}`)}</p>
    <p>${escapeHtml(outcomeText(claim))}</p>
    ${promiseNote(claim)}
    ${defenceNote(claim)}${proceedingList({ proceedings: claim.proceedings ?? [] }, 'Klage gegen Sie')}
    ${claim.items.some((item) => item.outcome !== 'insured' || (item.decision && item.decision.outcome !== 'full')) ? objection(variant) : ''}
    ${demandSection(claim)}${advanceSection(claim)}${claimChoice(claim, consent)}
    ${claim.items.some((item) => Number((item.decision || item.advance)?.amount || 0) > Number(item.paid || 0)) ? '<p>Vor einer Auszahlung folgt noch eine interne Freigabe.</p>' : ''}
    ${claim.statements ? itemList(claim.items, checked) + itemForm(kinds) + statementList(claim.statements) + supplementForm + partySection(claim) + fileSection(claim.attachments, 'customer') + comparisonNote(claim) : '<button data-element="portal.claim.open" type="button" class="filter" data-open>Angaben anzeigen</button>'}</article>`;
}

export async function mountOwnClaims(root) {
  root.innerHTML = `<div class="page-heading"><h1>Meine Schäden</h1><p>Schäden melden und den Stand einsehen.</p></div>
    <p role="status" aria-live="polite"></p>
    <section class="detail-panel"><h2>Gemeldete Schäden</h2><div data-list></div></section>
    <section class="detail-panel"><h2>Schaden melden</h2>${info('claim.report')}<div data-report></div></section>`;
  const status = root.querySelector('[role="status"]'), list = root.querySelector('[data-list]');
  const report = root.querySelector('[data-report]');
  const show = (claim) => { list.querySelector(`[data-id="${CSS.escape(claim.id)}"]`).outerHTML = ownClaim(claim, kinds, place.variant, consent); seen(); };
  let kinds = [], consent = null, place = { variant: 'standard', report() {} };
  const seen = () => { if (list.querySelector('[data-objection]')) place.report('view'); };

  async function load() {
    const [{ claims, damage_kinds: known }, { policies }, loaded] = await Promise.all([request(BASE), request('/api/customer/policies'), loadConsent().catch(() => null)]);
    consent = loaded;  // Fehlt der Hinweistext, lässt sich ein Schaden trotzdem melden.
    kinds = known;
    list.innerHTML = claims.map((claim) => ownClaim(claim, [], place.variant)).join('') || '<p>Noch kein Schaden gemeldet.</p>';
    seen();
    report.innerHTML = policies.length ? reportForm(kinds, policyChoice(policies), reportChoice(consent)) : '<p>Zu Ihrem Konto gibt es keinen Vertrag.</p>';
  }

  list.addEventListener('click', async (event) => {
    if (event.target.closest('[data-objection] a')) place.report('click');
    if (!event.target.closest('[data-open]')) return;
    try { show((await request(`${BASE}/${event.target.closest('[data-id]').dataset.id}`)).claim); }
    catch (error) { status.textContent = error.message; }
  });
  handleItems(root, () => kinds);
  handleForms(root, status, async (action, form, element) => {
    if (action === 'report') {
      const { claim } = await request(BASE, { ...reportBody(form), ...reportChoiceBody(form) });
      await load();
      show(claim);
      status.textContent = `Ihre Meldung ist unter ${claim.number} gespeichert. ${outcomeText(claim)}.`;
    } else if (action.startsWith('dialogue')) {
      const card = element.closest('[data-id]').dataset.id, position = form.get('position');
      show((await request(`${BASE}/${card}/${action}`, dialogueBody(form))).claim);
      status.textContent = action === 'dialogue' ? 'Antwort gespeichert.' : 'Ihre Antworten sind gespeichert.';
      showDialogue(list.querySelector(`[data-id="${CSS.escape(card)}"]`), position);
      return;
    } else if (action.startsWith('instant-decision')) {
      const body = claimChoiceBody(action, consent);
      show((await request(`${BASE}/${element.closest('[data-id]').dataset.id}/instant-decision`, body)).claim);
      status.textContent = body.granted ? 'Einwilligung gespeichert.' : 'Einwilligung zurückgenommen.';
    } else if (action === 'demand') {
      const card = element.closest('[data-id]').dataset.id, { claim } = await request(`${BASE}/${card}/demand`, demandBody(form));
      show(claim);
      status.textContent = claim.items.every((item) => item.decision) ? 'Ihre Angaben sind gespeichert. Wir übernehmen den Schaden, die Entscheidung steht unten.' : 'Ihre Angaben sind gespeichert. Eine Person prüft Ihren Schaden.';
    } else if (action === 'parties') {
      show((await request(`${BASE}/${element.closest('[data-id]').dataset.id}/parties`, partyBody(form))).claim);
      status.textContent = 'Beteiligter gespeichert.';
    } else if (action === 'attachments') {
      const path = `${BASE}/${element.closest('[data-id]').dataset.id}`, file = await upload(`${path}/attachments`, form.get('file'));
      show((await request(path)).claim);
      status.textContent = uploadMessage(file);
    } else {
      show((await request(`${BASE}/${element.closest('[data-id]').dataset.id}/${action}`,
        action === 'items' ? itemBodies(form)[0] : action === 'advance-request' ? {} : { description: form.get('description') })).claim);
      status.textContent = action === 'items' ? 'Teilschaden gespeichert.' : action === 'advance-request' ? 'Ihr Verlangen ist gespeichert. Wir antworten Ihnen schriftlich.' : 'Ergänzung gespeichert.';
    }
    window.scrollTo(0, 0);
  });
  place = await experience('portal.dispute.file_button');
  try { await load(); } catch (error) { status.textContent = error.message; }
}
