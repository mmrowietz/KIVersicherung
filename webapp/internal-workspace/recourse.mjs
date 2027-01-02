/** Rückgriff bei Dritten: Beteiligte am Schaden, Forderung, Antworten und Eingänge, dazu Fehlalarme der Auffälligkeiten. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf, today } from '../shared/dates.mjs';
import { info } from '../shared/info.mjs';

const BASE = '/api/internal/recourse';
const options = (known, selected) => Object.entries(known).map(([code, label]) => `<option value="${escapeHtml(code)}"${code === selected ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('');
const list = (rows, empty) => rows.length ? `<ul>${rows.map((row) => `<li>${row}</li>`).join('')}</ul>` : empty ? `<p>${empty}</p>` : '';
const details = (title, body) => `<details><summary>${escapeHtml(title)}</summary>${body}</details>`;
const form = (action, body, button, primary = false) => `<form class="application-form" data-claim="${action}">${body}<button class="${primary ? 'primary-button' : 'filter'}">${button}</button></form>`;
const reason = (label = 'Begründung') => `<label>${label} <textarea name="reason" rows="3" maxlength="1000" required></textarea></label>`;
const money = (amount, currency = 'EUR') => `${amount} ${currency}`;
const LIVE = ['demanded', 'disputed'];

// Beteiligte in der Schadenakte

function partyFields(data, party = {}) {
  const text = (label, name, required = false) => `<label>${label} <input name="${name}" maxlength="200" value="${escapeHtml(party[name])}"${required ? ' required' : ''}></label>`;
  const choice = (label, name, known) => `<label>${label} <select name="${name}" required>${party[name] ? '' : '<option value="">Bitte wählen</option>'}${options(known, party[name])}</select></label>`;
  return `${party.root_id ? `<input type="hidden" name="party_id" value="${Number(party.root_id)}">` : ''}${choice('Art', 'kind', data.kinds)}${text('Name', 'name', true)}
    ${text('Straße und Hausnummer', 'street')}${text('Postleitzahl', 'postal_code')}${text('Ort', 'city')}
    ${choice('Beziehung zum Kunden', 'relation', data.relations)}${choice('Haftet nach der Akte mit', 'liable', data.liable)}
    <label>Beobachtungen, ohne Angaben zur Gesundheit <textarea name="facts" rows="3" maxlength="1000" required>${escapeHtml(party.facts)}</textarea></label>`;
}

export function partySection(claim) {
  const data = claim.recourse;
  if (!data) return '';
  const rows = data.parties.map((party) => {
    const address = party.street ? `${party.street}, ${party.postal_code} ${party.city}` : 'Anschrift fehlt';
    return `<strong>${escapeHtml(party.name)}</strong>, ${escapeHtml(`${party.kind_label}, ${address}`)}<br>${escapeHtml(`Beziehung zum Kunden: ${party.relation_label} · Haftet mit: ${party.liable_label} · ${party.channel === 'customer' ? 'vom Kunden gemeldet' : `erfasst von ${party.recorded_by}`}${party.versions > 1 ? `, ${party.versions}. Fassung` : ''}`)}
      <br><span class="claim-text">${escapeHtml(party.facts)}</span>${details('Angaben berichtigen', form('parties', partyFields(data, party), 'Neue Fassung speichern', true))}`;
  });
  const check = data.check ? `<p>${escapeHtml(`Prüfung am ${dayOf(data.check.recorded_at)}, gezahlt ${money(data.check.paid)}, Regel ${data.check.ruleset}:`)}</p>${list(data.check.reasons.map(escapeHtml))}`
    : '<p>Nach der ersten Zahlung prüft eine Regel, ob ein Dritter mithaftet.</p>';
  return `<h3>Weitere Beteiligte und Rückgriff</h3>${info('claim.recourse')}${list(rows, 'Kein weiterer Beteiligter erfasst.')}${check}
    ${list(data.cases.map((item) => `<a href="#/recourse/${Number(item.id)}">${escapeHtml(item.number)}</a> ${escapeHtml(`${item.state_label}, offen ${money(item.remaining)}`)}`))}
    ${details('Beteiligten erfassen', form('parties', partyFields(data), 'Beteiligten speichern', true))}`;
}

export function partyBody(data) {
  const values = Object.fromEntries(['kind', 'name', 'relation', 'liable', 'facts'].map((name) => [name, (data.get(name) ?? '').trim()]));
  for (const name of ['street', 'postal_code', 'city']) values[name] = (data.get(name) ?? '').trim() || null;
  return data.get('party_id') ? { ...values, party_id: Number(data.get('party_id')) } : values;
}

// Liste

export function caseRow(item) {
  const facts = [item.party_name, `Schaden ${item.claim_number}`, item.amount && `gefordert ${money(item.amount, item.currency)}`, LIVE.includes(item.state) && `offen ${money(item.remaining, item.currency)}`,
    LIVE.includes(item.state) && `Frist ${item.due_on}`, item.claimed && 'vor Gericht'].filter(Boolean).join(' · ');
  const badges = [item.changed && 'Zahlung geändert', item.limitation?.warn && item.limitation.label].filter(Boolean);
  return `<article class="application-card"><h3><a href="#/recourse/${Number(item.id)}">${escapeHtml(item.number)}</a> <span class="badge">${escapeHtml(item.state_label)}</span>${badges.map((text) => ` <strong class="badge">${escapeHtml(text)}</strong>`).join('')}</h3><p>${escapeHtml(facts)}</p></article>`;
}

export function hintFacts({ facts, rules }, canSwitch) {
  return facts.map((fact) => {
    const choice = `<input type="hidden" name="kind" value="${escapeHtml(fact.kind)}">`;
    const change = (active, label) => form(`hint/${active ? 'on' : 'off'}`, choice + reason(), label, !active);
    const actions = !canSwitch ? '' : fact.active ? details('Tatsache abschalten', change(false, 'Abschalten')) + (fact.alarm ? details('Bewusst beibehalten', change(true, 'Beibehalten')) : '')
      : details('Tatsache wieder einschalten', change(true, 'Einschalten'));
    return `<article class="application-card"><h3>${escapeHtml(fact.label)} <span class="badge">${fact.active ? 'Eingeschaltet' : 'Abgeschaltet'}</span>${fact.alarm ? ' <strong class="badge">Viele Fehlalarme</strong>' : ''}</h3>
      <p>${escapeHtml(fact.text)}</p><p>${escapeHtml(`Geprüft: ${fact.reviewed}, davon harmlos: ${fact.harmless}. Seit dem letzten Beschluss: ${fact.reviewed_since}, davon harmlos: ${fact.harmless_since}.`)}</p>
      ${fact.last ? `<p>${escapeHtml(`Beschluss vom ${dayOf(fact.last.recorded_at)} von ${fact.last.recorded_by}: ${fact.last.reason}`)}</p>` : ''}${actions}</article>`;
  }).join('') + `<p class="scope-note">Ab ${Number(rules.count)} Prüfungen mit mindestens ${escapeHtml(rules.share)} % harmlosen Treffern entscheidet die Geschäftsleitung. Die Regel ändert sich nie selbst.</p>`;
}

export function overviewView(data) {
  const hidden = data.total - data.running.length - data.finished.length;
  return `<section class="detail-panel"><h2>Laufende Fälle (${data.running.length})</h2>${data.running.map(caseRow).join('') || '<p>Kein Rückgriff offen.</p>'}</section>
    ${data.missing.length ? `<section class="detail-panel"><h2>Beteiligter fehlt</h2><p>Nach den Antworten hat ein anderer den Schaden verursacht.</p>${list(data.missing.map((item) => `<a href="#/claims/${escapeHtml(item.claim_id)}">${escapeHtml(item.number)}</a>`))}</section>` : ''}
    <section class="detail-panel"><h2>Abgeschlossen</h2>${data.finished.map(caseRow).join('') || '<p>Noch nichts abgeschlossen.</p>'}${hidden > 0 ? `<p>${hidden} ältere Fälle werden nicht angezeigt.</p>` : ''}</section>
    <section class="detail-panel"><h2>Auffälligkeiten und Fehlalarme</h2><p>Die Regel sucht in offenen Schäden nach diesen Tatsachen. Die Zahlen enthalten keinen Bezug zu Personen.</p>${hintFacts(data.hints, data.can_switch)}</section>`;
}

// Fall

function decisionText(entry) {
  const head = `${dayOf(entry.recorded_at)}, ${entry.recorded_by}: ${entry.kind === 'demand' ? `${money(entry.amount, entry.currency)} gefordert, ${entry.share} % von ${money(entry.paid, entry.currency)}, Frist ${entry.due_on}` : 'Nicht weiterverfolgt'}`;
  return `${escapeHtml(head)}<br><span class="claim-text">${escapeHtml(entry.reason)}</span>${entry.letter ? details('Wortlaut der Forderung', `<pre class="claim-text">${escapeHtml(entry.letter)}</pre>`) : ''}`;
}

/** Nur anbieten, was diese Person tun darf. Geprüft wird trotzdem im Server. */
export function caseView(item, canDecide) {
  const live = LIVE.includes(item.state), { proposal } = item, done = item.state === 'dropped';
  const demand = canDecide && !done && !item.claimed ? details(item.amount ? 'Forderung ändern' : 'Zahlung fordern', `<p>Vorschlag nach Köpfen: ${Number(proposal.share)} % von ${escapeHtml(money(item.paid, item.currency))}, also ${escapeHtml(money(proposal.amount, item.currency))}.</p>` + form('demand', `<label>Anteil in Prozent <input name="share" type="number" min="1" max="100" step="1" value="${Number(proposal.share)}" required></label>${reason('Begründung, steht im Schreiben')}
      ${proposal.customer_part ? '<label class="check"><input type="checkbox" name="customer_first" required> Der Kunde trägt einen Teil selbst. Seine Ansprüche gehen vor und sind berücksichtigt.</label>' : ''}
      <p class="scope-note">Die App schreibt die Forderung mit den Angaben zum Datenschutz. Sie versendet nichts.</p>`, 'Forderung speichern', true)) : '';
  const answer = live ? details('Antwort erfassen', form('answer', `<label>Ergebnis <select name="outcome" required>${options(item.answer_outcomes)}</select></label><label>Inhalt <textarea name="content" rows="3" maxlength="4000" required></textarea></label>
      <label>Eingegangen am <input name="received_on" type="date" value="${today()}" max="${today()}" required></label>`, 'Antwort speichern', true)) : '';
  const kinds = canDecide && !item.claimed ? item.receipt_kinds : { payment: item.receipt_kinds.payment };
  const receipt = live ? details('Zahlung oder Verzicht erfassen', form('receipts', `<label>Art <select name="kind" required>${options(kinds)}</select></label>
      <label>Betrag in EUR <input name="amount" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?" value="${escapeHtml(item.remaining)}" required></label>${reason('Beleg oder Grund')}`, 'Speichern', true)) : '';
  const drop = canDecide && !item.claimed && (['open', ...LIVE].includes(item.state) || item.changed) && !done ? details('Nicht weiterverfolgen', form('drop', reason(), 'Rückgriff beenden')) : '';
  const notes = [proposal.contested && 'Zum Schaden läuft ein Einspruch oder Verfahren.', item.changed && 'Seit der Forderung haben sich die Zahlungen geändert.', item.claimed && 'Diese Forderung wird gerichtlich geltend gemacht.',
    item.party.relation === 'unknown' && 'Die Beziehung zum Kunden ist noch nicht geklärt.', !item.party.street && 'Die Anschrift fehlt.'].filter(Boolean);
  return `<p><a href="#/recourse">Zur Liste</a></p><h2>${escapeHtml(`Rückgriff ${item.number}`)} <span class="badge">${escapeHtml(item.state_label)}</span></h2>
    <p><a href="#/claims/${escapeHtml(item.claim_id)}">${escapeHtml(`Schaden ${item.claim_number}`)}</a> ${escapeHtml(`vom ${item.occurred_on} · gezahlt ${money(item.paid, item.currency)} · offen ${money(item.remaining, item.currency)} · ${item.limitation.label}`)}</p>
    <h3>Beteiligter</h3><p><strong>${escapeHtml(item.party.name)}</strong>, ${escapeHtml(`${item.party.kind_label} · Beziehung zum Kunden: ${item.party.relation_label} · Haftet mit: ${item.party.liable_label}`)}<br><span class="claim-text">${escapeHtml(item.party.facts)}</span></p>
    <p class="scope-note">Angaben zum Beteiligten berichtigen Sie in der Schadenakte.</p>
    ${notes.length ? `<div class="notice">${notes.map(escapeHtml).join(' ')}</div>` : ''}
    <h3>Prüfung der Regel</h3>${list(item.reasons.map(escapeHtml), 'Noch keine Prüfung.')}
    ${canDecide || done ? '' : '<p class="scope-note">Fordern, beenden und verzichten kann nur die Rolle „legal“.</p>'}${demand}${answer}${receipt}${drop}
    ${item.state === 'disputed' || live && item.due_on < today() ? '<p class="scope-note">Eine Klage schlagen Sie unter <a href="#/recoveries">Forderungen</a> vor.</p>' : ''}
    <h3>Verlauf</h3>${list(item.decisions.map(decisionText), 'Noch keine Forderung.')}
    ${list(item.answers.map((entry) => `${escapeHtml(`Antwort vom ${entry.received_on}: ${entry.outcome_label}, erfasst von ${entry.recorded_by}`)}<br><span class="claim-text">${escapeHtml(entry.content)}</span>`))}
    ${list(item.receipts.map((entry) => escapeHtml(`${dayOf(entry.recorded_at)}, ${entry.recorded_by}: ${entry.kind_label} ${money(entry.amount, entry.currency)}. ${entry.reason}`)))}`;
}

/** Ziel und Inhalt einer Anfrage. */
export function recourseRequest(action, data, id) {
  if (action.startsWith('hint/')) return [`${BASE}/hints/${encodeURIComponent(data.get('kind'))}`, { active: action === 'hint/on', reason: data.get('reason') }];
  const values = Object.fromEntries(data);
  if (action === 'demand') return [`${BASE}/${id}/demand`, { share: Number(values.share), customer_first: values.customer_first !== undefined, reason: values.reason }];
  if (action === 'receipts') values.amount = values.amount.trim().replace(',', '.');
  return [`${BASE}/${id}/${action}`, values];
}

const messages = { demand: 'Forderung gespeichert. Bitte versenden Sie das Schreiben außerhalb der App.', drop: 'Rückgriff beendet.', answer: 'Antwort gespeichert.', receipts: 'Gespeichert.' };

export async function mountRecourse(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Rückgriff</h1><p>Geld von Dritten zurückholen, die einen Schaden mitverursacht haben.</p></div><p role="status" aria-live="polite"></p><div data-view></div>`;
  const status = root.querySelector('[role="status"]'), view = root.querySelector('[data-view]');
  const show = (result) => { view.innerHTML = result.case ? `<section class="detail-panel">${caseView(result.case, result.can_decide)}</section>` : overviewView(result); };
  handleForms(root, status, async (action, data) => {
    show(await request(...recourseRequest(action, data, id)));
    status.textContent = messages[action] ?? 'Beschluss gespeichert.';
    window.scrollTo(0, 0);
  });
  try { show(await request(id ? `${BASE}/${encodeURIComponent(id)}` : BASE)); } catch (error) { status.textContent = error.message; }
}
