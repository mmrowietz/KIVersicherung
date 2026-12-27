/** Begründungskatalog: Fassungen, Freigaben und Freitexte, zu denen eine Begründung fehlte. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/decision-reasons';
const field = (label, name, value = '', attributes = 'maxlength="300"') => `<label>${label} <input name="${name}" value="${escapeHtml(value)}" ${attributes}></label>`;
const note = (action, number, label, button) => `<form class="application-form" data-reason-action="${action}" data-number="${Number(number)}">
  ${field(label, 'note', '', 'maxlength="300" required')}<button class="filter">${button}</button></form>`;

/** Neue Begründung, neue Fassung oder Vorschlag aus einem Freitext. Vorgang und Ausgang stehen in einem Feld. */
export function proposalForm(events, values = {}, gap = null) {
  const chosen = values.event_code && `${values.event_code}/${values.outcome}`;
  const fixed = Boolean(chosen);
  return `<form class="application-form" data-reason-action="propose"${gap ? ` data-gap="${Number(gap)}"` : ''}>
    ${fixed ? `<input type="hidden" name="target" value="${escapeHtml(chosen)}">` : `<label>Vorgang und Ergebnis <select name="target" required><option value="">Bitte wählen</option>${events.map((event) =>
    `<optgroup label="${escapeHtml(event.label)}">${event.outcomes.map((item) => `<option value="${escapeHtml(`${event.code}/${item.code}`)}">${escapeHtml(item.label)}</option>`).join('')}</optgroup>`).join('')}</select></label>`}
    ${values.code ? `<input type="hidden" name="code" value="${escapeHtml(values.code)}">` : field('Kennung, etwa claim-late-notice', 'code', '', 'maxlength="60" pattern="[a-z][a-z0-9]*(-[a-z0-9]+)+" required')}
    ${field('Kurztext für die Auswahl', 'title', values.title, 'maxlength="100" required')}
    <label>Text für den Kunden <textarea name="text" rows="3" maxlength="500" required>${escapeHtml(values.text)}</textarea></label>
    <div data-placeholders>${fixed ? placeholderList(events, values.event_code) : ''}</div>
    ${field('Voraussetzung, wann die Begründung passt', 'condition', values.condition, 'maxlength="300" required')}${field('Vorschrift oder Klausel', 'provisions', values.provisions, 'maxlength="300" required')}
    <button class="primary-button">Zur Freigabe vorschlagen</button></form>`;
}

export function placeholderList(events, code) {
  const known = events.find((event) => event.code === code)?.placeholders ?? [];
  return known.length ? `<p>Platzhalter für diesen Vorgang:</p><ul>${known.map((item) =>
    `<li><code>{${escapeHtml(item.name)}}</code> ${escapeHtml(item.label)}${item.auto ? ', trägt die App ein' : ''}</li>`).join('')}</ul>` : '';
}

export function reasonCard(item, events, canDecide) {
  const facts = [`Kennung ${item.code}`, `Fassung ${item.version}`, item.condition && `Voraussetzung: ${item.condition}`, item.provisions && `Grundlage: ${item.provisions}`,
    `${item.used}-mal gewählt, davon ${item.suggested}-mal vorgeschlagen`].filter(Boolean).join(' · ');
  const history = [`Vorgeschlagen am ${dayOf(item.recorded_at)} von ${item.recorded_by}`, item.decided_at && `${item.state_label} am ${dayOf(item.decided_at)} von ${item.decided_by}`,
    item.note && `Anmerkung: ${item.note}`].filter(Boolean).join(' · ');
  const actions = item.state === 'proposed' ? (canDecide ? `<form class="application-form" data-reason-action="release" data-number="${Number(item.id)}"><button class="primary-button">Freigeben</button></form>
      ${note('reject', item.id, 'Grund der Ablehnung', 'Ablehnen')}` : '<p>Wartet auf die Freigabe durch die Rolle legal.</p>')
    : item.state === 'released' ? `<details><summary>Neue Fassung vorschlagen</summary>${proposalForm(events, item)}</details>
      ${canDecide ? `<details><summary>Außer Kraft setzen</summary>${note('retire', item.id, 'Grund', 'Außer Kraft setzen')}</details>` : ''}` : '';
  return `<article class="application-card"><h3>${escapeHtml(item.title)} <span class="badge">${escapeHtml(`${item.outcome_label}, ${item.state_label}`)}</span></h3>
    <p class="claim-text">${escapeHtml(item.text)}</p><p><small>${escapeHtml(facts)}<br>${escapeHtml(history)}</small></p>${actions}</article>`;
}

export function gapCard(gap, events) {
  const about = [gap.claim_number ? `Schaden ${gap.claim_number}` : `Police ${gap.policy_id}`, events.find((event) => event.code === gap.event_code)?.label, gap.outcome_label,
    `${dayOf(gap.recorded_at)} von ${gap.recorded_by}`].join(' · ');
  return `<article class="application-card"><h3>${escapeHtml(gap.missing)}</h3><p>${escapeHtml(about)}</p><p class="claim-text">${escapeHtml(gap.text)}</p>
    <details><summary>Als Begründung vorschlagen</summary><p>Der Freitext wird nicht übernommen, weil er Angaben zu einer Person enthalten kann. Bitte allgemein formulieren.</p>${
  proposalForm(events, { event_code: gap.event_code, outcome: gap.outcome }, gap.id)}</details>
    <details><summary>Kein neuer Eintrag nötig</summary>${note('dismiss', gap.id, 'Grund', 'Abschließen')}</details></article>`;
}

export function catalogView({ reasons, gaps, totals, events, can_decide: canDecide }) {
  const of = (...states) => reasons.filter((item) => states.includes(item.state)), cards = (items) => items.map((item) => reasonCard(item, events, canDecide)).join('');
  const proposals = of('proposed'), past = of('superseded', 'rejected', 'retired');
  return `<section class="detail-panel"><h2>Nutzung</h2><p>${escapeHtml(totals.used
    ? `Begründete Entscheidungen: ${totals.used}, davon nach einem Vorschlag: ${totals.suggested}, mit Freitext: ${totals.free_text}.` : 'Noch keine Entscheidung aus dem Katalog begründet.')}</p></section>
    <section class="detail-panel"><h2>Wartet auf Freigabe (${proposals.length})</h2>${cards(proposals) || '<p>Kein Vorschlag offen.</p>'}</section>
    <section class="detail-panel"><h2>Freitexte ohne passende Begründung (${gaps.length})</h2>${gaps.map((gap) => gapCard(gap, events)).join('') || '<p>Kein Freitext offen.</p>'}</section>
    <section class="detail-panel"><h2>Neue Begründung</h2>${proposalForm(events)}</section>
    <section class="detail-panel"><h2>Freigegebene Begründungen</h2>${events.map((event) => {
    const items = of('released').filter((item) => item.event_code === event.code);
    return `<details><summary>${escapeHtml(`${event.label} (${items.length})`)}</summary>${cards(items) || '<p>Keine Begründung freigegeben. Entscheidungen brauchen dann einen Freitext.</p>'}</details>`;
  }).join('')}</section>
    ${past.length ? `<section class="detail-panel"><h2>Frühere Fassungen</h2><details><summary>${past.length} anzeigen</summary>${cards(past)}</details></section>` : ''}`;
}

export function actionRequest(action, form, { number, gap } = {}) {
  if (action !== 'propose') return [action === 'dismiss' ? `${BASE}/gaps/${number}/dismiss` : `${BASE}/${number}/${action}`, action === 'release' ? {} : { note: form.get('note').trim() }];
  const [event_code, outcome] = form.get('target').split('/'), value = (name) => form.get(name).trim();
  return [BASE, { code: value('code'), event_code, outcome, title: value('title'), text: value('text'),
    condition: value('condition'), provisions: value('provisions'), ...(gap && { gap: Number(gap) }) }];
}

const messages = { propose: 'Vorschlag gespeichert.', release: 'Begründung freigegeben. Sie steht ab sofort zur Wahl.', reject: 'Vorschlag abgelehnt.',
  retire: 'Begründung außer Kraft gesetzt.', dismiss: 'Freitext abgeschlossen.' };

export async function mountReasonCatalog(root) {
  root.innerHTML = `<div class="page-heading"><h1>Begründungen</h1><p>Texte, mit denen Personen ihre Entscheidungen begründen.</p></div>
    <p role="status" aria-live="polite"></p><div data-catalog></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-catalog]');
  let events = [];
  async function load() {
    const result = await request(BASE);
    events = result.events;
    content.innerHTML = catalogView(result);
  }
  content.addEventListener('change', (event) => {
    if (event.target.matches('select[name="target"]')) event.target.form.querySelector('[data-placeholders]').innerHTML = placeholderList(events, event.target.value.split('/')[0]);
  });
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, button = form.querySelector('button'), { reasonAction } = form.dataset;
    button.disabled = true;
    try {
      await request(...actionRequest(reasonAction, new FormData(form), form.dataset));
      await load();
      status.textContent = messages[reasonAction];
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
