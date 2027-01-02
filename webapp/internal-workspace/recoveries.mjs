/** Eigene Mahnbescheide und Klagen: durchsetzbare Forderungen, Vorschlag, Freigabe und Verfahren. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { momentOf } from '../shared/mailbox.mjs';
import { choices, choose } from './dispute-review.mjs';
import { deadlineBadges, grouped, proceedingBody, proceedingMessages, proceedingView } from './proceedings.mjs';

const BASE = '/api/internal/recoveries';
const DECISIONS = { approved: 'Freigegeben', rejected: 'Abgelehnt', withdrawn: 'Zurückgezogen', lapsed: 'Verfallen' };
const money = (amount, currency = 'EUR') => `${amount} ${currency}`;
const reason = (label) => `<label>${label} <textarea name="reason" rows="2" maxlength="4000" required></textarea></label>`;
const overdue = (item) => item.limitation?.warn ? ` <strong class="badge">${escapeHtml(item.limitation.label)}</strong>` : '';
const about = (item) => item.recourse_id ? 'Rückgriff bei einem Dritten' : item.claim_id ? `Rückforderung zu Vertrag ${item.policy_id}` : `Beiträge zu Vertrag ${item.policy_id}`;

/** Vorschlag zu ausgewählten Forderungen. Beträge lassen sich nicht ändern, sie stammen aus dem Konto. */
export function proposalForm(owner, items, routes) {
  const hidden = ['policy_id', 'customer_id', 'claim_id', 'recourse_id', 'previous_id'].filter((name) => owner[name]).map((name) =>
    `<input type="hidden" name="${name}" value="${escapeHtml(owner[name])}">`).join('');
  return `<form class="application-form" data-claim="proposal">${hidden}
    <fieldset><legend>Forderungen</legend>${items.map((item) => `<label class="check"><input type="checkbox" name="items.${escapeHtml(item.key)}" checked> ${
    escapeHtml(`${item.label}, fällig ${item.due}, offen ${money(item.open)}`)}${item.limitation ? (item.limitation.warn ? overdue(item) : escapeHtml(`, ${item.limitation.label}`)) : ''}</label>`).join('')}</fieldset>
    ${Object.keys(routes).length === 1 ? `<input type="hidden" name="route" value="${escapeHtml(Object.keys(routes)[0])}">`
    : `<label>Weg <select name="route" required>${choose}${choices(routes)}</select></label>`}
    ${reason('Begründung')}<button class="primary-button">Zur Freigabe vorschlagen</button></form>`;
}

export function receivableCard(entry, routes) {
  return `<article class="application-card"><h3>${escapeHtml(entry.recourse_id ? `Rückgriff zu Schaden ${entry.claim_number}` : entry.claim_number ? `Rückforderung zu Schaden ${entry.claim_number}` : `Beiträge zu Vertrag ${entry.policy_id}`)}</h3>
    <p>${escapeHtml([entry.customer_name, `offen ${money(entry.total, entry.currency)}`].join(' · '))}</p>
    <details><summary>Klage oder Mahnbescheid vorschlagen</summary>${proposalForm(entry, entry.items, routes)}</details></article>`;
}

export function recoveryRow(item) {
  return `<article class="application-card"><h3>${escapeHtml(`${item.number}, ${item.route_label}`)}${deadlineBadges(item)}</h3>
    <p>${escapeHtml([item.customer_name, about(item), `vorgeschlagen ${money(item.amount, item.currency)}`, item.proceeding ? `${item.proceeding}: ${item.proceeding_state}` : item.state_label,
    item.proceeding && (item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig')].filter(Boolean).join(' · '))}</p>
    <button type="button" class="filter" data-open="${escapeHtml(item.id)}">Akte öffnen</button></article>`;
}

export function recoveryLists({ receivables, running, finished, total, routes }) {
  const hidden = total - running.length - finished.length;
  return `<section class="detail-panel"><h2>Vorschläge und Verfahren (${running.length})</h2>${running.map(recoveryRow).join('') || '<p>Kein Vorschlag und kein eigenes Verfahren läuft.</p>'}</section>
    <section class="detail-panel"><h2>Durchsetzbare Forderungen (${receivables.length})</h2>
      <p class="scope-note">Beiträge erscheinen nach dem Ende des Mahnverfahrens, Rückforderungen 30 Tage nach der Schadenentscheidung, Rückgriffe nach Ablauf der Frist oder wenn der Dritte widerspricht. Bestrittene Beträge, Mahnsperren und Todesfälle fehlen hier. Die Verjährung ist berechnet und vor der Einreichung zu prüfen.</p>
      ${receivables.map((entry) => receivableCard(entry, routes)).join('') || '<p>Zurzeit ist keine Forderung durchsetzbar.</p>'}</section>
    <section class="detail-panel"><h2>Beendet</h2>${finished.map(recoveryRow).join('') || '<p>Noch nichts beendet.</p>'}${hidden > 0 ? `<p>${hidden} ältere Fälle werden nicht angezeigt.</p>` : ''}</section>`;
}

const line = (label, name, attributes = 'required') => `<label>${label} <input name="${name}" maxlength="200" ${attributes}></label>`;

/** Aufstellung zu einem Tag. Gerichte und Kunden sehen sie nicht, die App bucht weder Zinsen noch Kosten. */
export function statementView(item) {
  const { statement: s, currency } = item;
  if (!s) return '';
  return `<h3>Zinsen und Kosten bis ${escapeHtml(s.until)}</h3><table><tbody>
      <tr><th scope="row">Hauptforderung</th><td>${escapeHtml(money(s.principal, currency))}</td></tr>
      <tr><th scope="row">Verzugszinsen</th><td>${escapeHtml(money(s.interest, currency))}</td></tr>
      <tr><th scope="row">Gerichtsgebühr</th><td>${escapeHtml(money(s.court_fee, currency))}${Number(s.court_fee_credit) ? escapeHtml(`, davon ${money(s.court_fee_credit, currency)} schon mit dem Mahnbescheid gezahlt`) : ''}</td></tr>
      <tr><th scope="row">Zusammen</th><td>${escapeHtml(money(s.total, currency))}</td></tr></tbody></table>
    <ul>${s.items.map((entry) => `<li>Forderung ${Number(entry.position)}: ${escapeHtml(entry.interest_from ? `Zinsen ab ${entry.interest_from}, bisher ${money(entry.interest, currency)}` : 'Zinsen erst ab der Zustellung durch das Gericht')}</li>`).join('')}</ul>
    <p class="scope-note">Zinssatz ${escapeHtml(s.rate)} % im Jahr, zurzeit ${escapeHtml(money(s.daily_interest, currency))} je Tag.${s.rate_known ? '' : ' Für diesen Tag ist noch kein Basiszinssatz hinterlegt, gerechnet ist mit dem letzten bekannten.'}
      Anwalts- und Auslagenkosten fehlen. Zahlungen gleichen nach § 367 BGB zuerst Kosten, dann Zinsen und zuletzt die Hauptforderung aus. Das Beitragskonto kennt nur die Hauptforderung.</p>`;
}

function filingForm(item) {
  const order = item.route === 'payment_order', expired = item.items.some((part) => part.limitation?.state === 'expired');
  return `<h3>Einreichung eintragen</h3><p class="scope-note">Die App übermittelt nichts. ${order ? 'Den Antrag bearbeitet das zentrale Mahngericht am Sitz des Versicherers. Er nennt auch das Gericht für den Streitfall.' : ''}
    ${item.recourse_id ? `Der Gegner ist ein Dritter, § 215 VVG gilt für ihn nicht. Bitte prüfen Sie das zuständige Gericht, meist das am Wohnsitz oder Sitz: ${escapeHtml(item.residence)}.`
    : `Für eine Klage gegen den Kunden ist allein das Gericht an seinem Wohnsitz zuständig (§ 215 VVG). Zurzeit wohnt er in ${escapeHtml(item.residence)}.`}</p>
    <form class="application-form" data-claim="filing"><input type="hidden" name="residence" value="${escapeHtml(item.residence)}">
      ${line(order ? 'Mahngericht' : `Gericht am Wohnsitz oder Sitz (${escapeHtml(item.residence)})`, 'body')}
      ${order ? line(`Gericht für den Streitfall am Wohnsitz oder Sitz (${escapeHtml(item.residence)})`, 'venue') : ''}
      ${line('Aktenzeichen, falls bekannt', 'reference', '')}
      <label>Eingereicht am <input name="filed_on" type="date" value="${today()}" max="${today()}" required></label>
      ${expired ? '<p><strong>Mindestens eine Forderung ist nach der Berechnung verjährt.</strong> Beruft sich die Gegenseite darauf, geht die Klage insoweit verloren (§ 214 BGB).</p>' : ''}
      <label class="check"><input type="checkbox" required> Zuständigkeit und Verjährung sind geprüft.${expired ? ' Die Einreichung soll trotz der berechneten Verjährung erfolgen.' : ''}</label>
      <button class="primary-button">Einreichung speichern</button></form>`;
}

/** Bei der Einreichung gespeicherte Aufstellung. Ältere Verfahren haben keine. */
function filedStatement({ statement: s }) {
  return s ? `<p>Zur Einreichung berechnet: Zinsen bis ${escapeHtml(`${s.interest_until} ${money(s.interest, s.currency)}, Gerichtsgebühr ${money(s.court_fee, s.currency)}`)}.</p>` : '';
}

function steps(item) {
  const withdrawal = `<details><summary>Vorschlag zurückziehen</summary><form class="application-form" data-claim="withdrawal">${reason('Grund')}<button class="filter">Zurückziehen</button></form></details>`;
  if (item.state === 'open') {
    return `<h3>Freigabe</h3><p class="scope-note">Nötig ist eine Person mit der Rolle „legal“, die ${item.recourse_id ? 'den Rückgriff nicht selbst gefordert' : 'nicht über den Schaden entschieden'} hat.</p>
      <form class="application-form" data-claim="approval"><button class="primary-button">Freigeben</button></form>
      <details><summary>Ablehnen</summary><form class="application-form" data-claim="rejection">${reason('Begründung')}<button class="filter">Vorschlag ablehnen</button></form></details>${withdrawal}`;
  }
  return item.state === 'approved' ? filingForm(item) + withdrawal : '';
}

export function recoveryView(item) {
  return `<button type="button" class="filter" data-close>Zur Liste</button><h2>${escapeHtml(`${item.number}, ${item.route_label}`)}${deadlineBadges(item)}</h2>
    <p>${escapeHtml([`${item.recourse_id ? 'Gegner' : 'Kunde'}: ${item.customer_name}`, about(item), item.state_label, `heute offen ${money(item.open, item.currency)}`].join(' · '))}</p>
    <ol>${item.items.map((part) => `<li>${escapeHtml(`${part.label}, fällig ${part.due_date}: vorgeschlagen ${money(part.amount, part.currency)}, heute offen ${money(part.open, part.currency)}${part.limitation && !part.limitation.warn ? `, ${part.limitation.label}` : ''}`)}${overdue(part)}</li>`).join('')}</ol>
    ${statementView(item)}
    <h3>Vorschlag</h3><p>${escapeHtml(`${momentOf(item.recorded_at)}, ${item.recorded_by}`)}<br><span class="claim-text">${escapeHtml(item.reason)}</span></p>
    ${item.decisions.map((entry) => `<p><strong>${DECISIONS[entry.outcome]}</strong>, ${escapeHtml(`${momentOf(entry.recorded_at)}, ${entry.recorded_by}`)}${
    entry.reason ? `<br><span class="claim-text">${escapeHtml(entry.reason)}</span>` : ''}</p>`).join('')}
    ${steps(item)}
    ${item.continuation ? `<h3>Nach dem Widerspruch</h3><p class="scope-note">Eine Klage braucht einen neuen Vorschlag und eine neue Freigabe. Ohne Klage tragen Sie beim Mahnbescheid das Ende ein.</p>
      <details><summary>Klage vorschlagen</summary>${proposalForm({ ...item, previous_id: item.continuation.previous_id }, item.continuation.items, { recovery: 'Klage erheben' })}</details>` : ''}
    ${item.proceedings.length ? `<h3>Verfahren</h3><p class="scope-note">Ergebnis, Wirksamkeit und Umsetzung trägt nur die zuständige Person ein. Was dem Versicherer nicht zusteht, wird mit der Umsetzung erlassen.</p>
      ${item.proceedings.map((entry) => proceedingView(entry, item) + filedStatement(entry)).join('')}` : ''}`;
}

/** Vorschlag mit den angekreuzten Forderungen, leere Angaben ohne Pflicht entfallen. */
export function recoveryBody(action, fields) {
  if (action === 'proposal') {
    const items = grouped(fields, 'items').map(([key]) => key);  // Entfernt die einzelnen Felder.
    return { ...fields, ...(fields.recourse_id && { recourse_id: Number(fields.recourse_id) }), items };
  }
  if (action === 'filing' && !fields.reference?.trim()) delete fields.reference;
  return fields;
}

const messages = { proposal: 'Vorschlag gespeichert. Er wartet auf Freigabe.', approval: 'Freigegeben. Bitte reichen Sie außerhalb der App ein.', rejection: 'Abgelehnt.',
  withdrawal: 'Zurückgezogen.', filing: 'Einreichung gespeichert. Das Verfahren ist eröffnet.' };

export async function mountRecoveries(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Forderungen</h1><p>Offene Beiträge, Rückforderungen und Rückgriffe gerichtlich geltend machen.</p></div>
    <p role="status" aria-live="polite"></p><section class="detail-panel" data-view hidden></section><div data-overview></div>`;
  const status = root.querySelector('[role="status"]'), view = root.querySelector('[data-view]'), overview = root.querySelector('[data-overview]');
  let current = null;

  const load = async () => { overview.innerHTML = recoveryLists(await request(BASE)); };
  function show(item) {
    current = item;
    view.hidden = !item;
    overview.hidden = Boolean(item);
    view.innerHTML = item ? recoveryView(item) : '';
    window.scrollTo(0, 0);
  }

  root.addEventListener('click', async (event) => {
    const open = event.target.closest('[data-open]');
    if (!open && !event.target.closest('[data-close]')) return;
    status.textContent = '';
    try {
      if (open) show((await request(`${BASE}/${open.dataset.open}`)).recovery);
      else { show(null); await load(); }
    } catch (error) { status.textContent = error.message; }
  });
  handleForms(root, status, async (action, form, element) => {
    const fields = Object.fromEntries(form), { path } = element.dataset;
    const { recovery } = path ? await request(`/api/internal/${path}`, proceedingBody(action, fields))
      : await request(action === 'proposal' ? BASE : `${BASE}/${current.id}/${action}`, recoveryBody(action, fields));
    show(recovery);
    status.textContent = (path ? proceedingMessages : messages)[action];
  });
  try {
    await load();
    if (id) show((await request(`${BASE}/${encodeURIComponent(id)}`)).recovery);
  } catch (error) { status.textContent = error.message; }
}
