/** Große Schäden: Großschäden vorlegen, Renten, Sachverständige und die getrennte Gesundheitsakte. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { upload } from '../shared/mailbox.mjs';

const BASE = '/api/internal/injuries';
const options = (items) => Object.entries(items).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('');
const people = (names) => names.map((name) => `<option>${escapeHtml(name)}</option>`).join('');
const list = (rows, empty = 'Noch keine.') => rows.length ? `<ul>${rows.map((row) => `<li class="claim-text">${row}</li>`).join('')}</ul>` : `<p>${empty}</p>`;
const details = (title, body) => `<details><summary>${escapeHtml(title)}</summary>${body}</details>`;
const amountField = (name, label) => `<label>${label} <input name="${name}" inputmode="decimal" pattern="[0-9]{1,9}([.,][0-9]{1,2})?" required></label>`;
const reasonField = (label = 'Begründung', limit = 1000) => `<label>${label} <textarea name="reason" rows="3" maxlength="${limit}" required></textarea></label>`;
/** Jedes Formular nennt seine Aktion und das Ziel. Den Rest liest `injuryRequest`. */
const form = (action, target, body, button, extra = '') => `<form class="application-form" data-action="${action}" data-target="${escapeHtml(target)}"${extra}>${body}<button class="primary-button">${button}</button></form>`;

const ALERT = (text) => `<p role="alert">${escapeHtml(text)}</p>`;

function decisionText(entry, currency) {
  const what = entry.kind === 'end' ? `Ende am ${entry.ends_on}` : `${entry.amount} ${currency} je drei Monate ab ${entry.starts_on}${entry.ends_on ? ` bis ${entry.ends_on}` : ''}, Konto ${entry.iban}`;
  return escapeHtml(`${entry.kind_label} von ${entry.recorded_by}: ${what}. ${entry.reason} (${entry.state_label}${entry.approved_by ? ` von ${entry.approved_by}` : ''}${entry.approval_reason ? `: ${entry.approval_reason}` : ''})`);
}

/** Nur anbieten, was diese Person tun darf. Geprüft wird trotzdem im Server. */
export function annuityCard(item, { user, actuary, reviews }) {
  const open = item.open_decision, active = ['proposed', 'running'].includes(item.state);
  const reserved = open && (open.kind === 'end' || item.reserves.some((entry) => entry.decision_id === open.id));
  const reserver = open && item.reserves.find((entry) => entry.decision_id === open.id)?.recorded_by;
  const facts = [`${item.amount} ${item.currency} je drei Monate an ${item.recipient_name}`, item.next_due && `nächste Rate ${item.next_due}`, item.review_due && `Prüfung bis ${item.review_due}`,
    item.reserve && `Rückstellung ${item.reserve.remaining} ${item.currency}`, item.ends_on && `letzter Tag ${item.ends_on}`].filter(Boolean).join(' · ');
  const reserve = active && actuary === user && open?.recorded_by !== user ? details('Rückstellung bestätigen', form('reserve', item.id,
    `${amountField('amount', `Rückstellung in ${escapeHtml(item.currency)}`)}<label>Rechnungsgrundlage und Verfahren <textarea name="note" rows="2" maxlength="1000" required></textarea></label>`, 'Rückstellung bestätigen')) : '';
  const decide = open && open.recorded_by !== user && reserver !== user && reserved ? form('decide', item.id,
    `<label>Entscheidung <select name="outcome"><option value="approved">Freigeben</option><option value="rejected">Ablehnen</option></select></label><label>Begründung, nur bei Ablehnung <input name="reason" maxlength="1000"></label>`,
    'Entscheidung speichern', ` data-decision="${Number(open.id)}"`) : open ? `<p class="scope-note">${reserved ? 'Eine weitere Person gibt frei.' : `Zuerst bestätigt die Versicherungsmathematik die Rückstellung${actuary ? ` (${escapeHtml(actuary)})` : '. Dieses Amt ist nicht besetzt'}.`}</p>` : '';
  const running = item.state === 'running' ? details('Rente prüfen', form('review', item.id, `<label>Lebensnachweis vom <input name="alive_on" type="date" required></label>
      <label>Ergebnis <select name="outcome">${options(reviews)}</select></label>${reasonField()}<label>Nächste Prüfung <input name="next_on" type="date" required></label>`, 'Prüfung speichern'))
    + (open ? '' : details('Betrag oder Konto ändern', form('change', item.id, `${amountField('monthly', 'Betrag im Monat')}<label>IBAN <input name="iban" autocomplete="off" required></label>
      <label>Gilt ab <input name="starts_on" type="date" value="${escapeHtml(item.next_due ?? '')}" required></label>${reasonField()}`, 'Änderung festhalten'))
    + details('Rente beenden', form('end', item.id, `<label>Letzter Tag <input name="ends_on" type="date" required></label>${reasonField()}<p class="scope-note">Schon gezahlte Raten fordert die App nicht zurück.</p>`, 'Ende festhalten'))) : '';
  return `<article class="application-card"><h3>${escapeHtml(`Rente ${item.number}`)} <span class="badge">${escapeHtml(item.state_label)}</span></h3><p>${escapeHtml(facts)}</p>
    ${decide}${reserve}${running}${details('Verlauf', list([...item.decisions.map((entry) => decisionText(entry, item.currency)),
    ...item.reserves.map((entry) => escapeHtml(`Rückstellung ${entry.amount} ${item.currency} von ${entry.recorded_by}: ${entry.note}`)),
    ...item.reviews.map((entry) => escapeHtml(`Prüfung am ${dayOf(entry.recorded_at)} von ${entry.recorded_by}: ${entry.outcome_label}. ${entry.reason}`)),
    ...item.payments.map((entry) => escapeHtml(`Rate vom ${entry.due_on}: ${entry.amount} ${entry.currency}, Auftrag ${entry.order_number}`))]))}</article>`;
}

export function overviewView(data) {
  const claims = data.claims.map((item) => `<article class="application-card"><h3><a href="#/injuries/${encodeURIComponent(item.id)}">${escapeHtml(`Schaden ${item.number}`)}</a>${item.large ? ' <span class="badge">Großschaden</span>' : ''}</h3>
    <p>${escapeHtml([`Schadentag ${item.occurred_on}`, `Leistungen ${item.total} EUR`, item.injury && 'Personenschaden', item.waiting && 'Wartet auf die Geschäftsleitung', ...item.annuities.map((number) => `Rente ${number}`)].filter(Boolean).join(' · '))}</p></article>`).join('');
  const experts = data.experts.map((item) => `${escapeHtml(`${item.name}, ${item.field_label}, ${item.open} offene Aufträge, Konto ${item.iban}`)}${item.admitted ? '' : ` <span class="badge">Beendet</span> ${escapeHtml(item.end_reason)}`}
    ${item.admitted && data.can_decide ? details('Zulassung beenden', form('end-expert', item.id, reasonField(), 'Zulassung beenden')) : ''}`);
  const { staff, history } = data.admissions;
  return `<section class="detail-panel"><h2>Schäden</h2><p>Über ${escapeHtml(data.threshold)} EUR je Schaden entscheiden zwei Personen der Geschäftsleitung. Abgestimmt wird unter <a href="#/governance">Leitung und Beschlüsse</a>.</p>
      <div class="application-list">${claims || '<p>Noch keine.</p>'}</div></section>
    <section class="detail-panel"><h2>Offene Gutachten</h2>${list(data.commissions.map((item) => `<a href="#/injuries/${encodeURIComponent(item.claim_id)}">${escapeHtml(item.number)}</a> ${escapeHtml(`${item.expert_name}, Frist ${item.due_on}`)}`))}</section>
    <section class="detail-panel"><h2>Sachverständige</h2>${list(experts)}
      ${data.can_decide ? details('Stelle zulassen', form('admit-expert', '', `<label>Name <input name="name" maxlength="200" required></label><label>Fachgebiet <select name="field">${options(data.fields)}</select></label>
        <label>Kontakt <input name="contact" maxlength="200" required></label><label>IBAN <input name="iban" autocomplete="off" required></label>
        <label>Nachweis der Eignung <textarea name="qualification" rows="2" maxlength="1000" required></textarea></label><label>Prüfung der Unabhängigkeit <textarea name="independence" rows="2" maxlength="1000" required></textarea></label>
        <label>Prüfung des Datenschutzes <textarea name="privacy" rows="2" maxlength="1000" required></textarea></label>`, 'Zulassen')) : '<p class="scope-note">Die Geschäftsleitung entscheidet über die Zulassung.</p>'}</section>
    <section class="detail-panel"><h2>Zugelassen für Gesundheitsakten</h2>${list(staff.map(escapeHtml), 'Niemand.')}
      ${data.can_decide ? form('admit-staff', '', `<label>Person <select name="person">${people(data.suitable.filter((name) => name !== data.user))}</select></label>
        <label>Entscheidung <select name="outcome"><option value="admitted">Zulassen</option><option value="ended">Beenden</option></select></label><label>Begründung <input name="reason" maxlength="200" required></label>`, 'Speichern') : ''}
      ${details('Verlauf', list(history.map((item) => escapeHtml(`${dayOf(item.recorded_at)}, ${item.recorded_by}: ${item.person} ${item.outcome === 'admitted' ? 'zugelassen' : 'beendet'}. ${item.reason}`))))}</section>
    ${data.access ? `<section class="detail-panel"><h2>Zugriffe auf Gesundheitsakten</h2><p>Die neuesten 500, ohne Inhalte.</p>${list(data.access.map((item) =>
    `<a href="#/injuries/${encodeURIComponent(item.claim_id)}">${escapeHtml(dayOf(item.recorded_at))}</a> ${escapeHtml(`${item.recorded_by}, Nr. ${item.position}: ${item.action_label}`)}${item.outcome === 'refused' ? ' <span class="badge">Abgewiesen</span>' : ''}`))}</section>` : ''}`;
}

function commissionCard(item, data) {
  const open = item.state === 'commissioned';
  return `<article class="application-card"><h3>${escapeHtml(`Gutachten ${item.number}`)} <span class="badge">${escapeHtml(item.state_label)}</span></h3>
    <p>${escapeHtml(`${item.expert_name}, Nr. ${item.position}, Frist ${item.due_on}, Honorar ${item.fee} ${item.currency}`)}</p>
    ${item.result ? `<p class="claim-text">${escapeHtml([item.result.finding_label, item.result.summary].filter(Boolean).join('. '))}</p>` : ''}
    ${item.result?.finding === 'contradicts' ? '<p class="scope-note">Das Gutachten entscheidet nichts. Eine Person würdigt es und entscheidet über den Schaden.</p>' : ''}
    ${list(item.invoices.map((entry) => escapeHtml(`Rechnung ${entry.number} über ${entry.amount} ${entry.currency}: ${entry.outcome === 'paid' ? 'bezahlt' : 'abgewiesen'}. ${entry.reason}`)), '')}
    ${open ? details('Ergebnis erfassen', form('result', item.id, `<label>Ergebnis <select name="finding">${options(data.findings)}<option value="">Auftrag zurückgezogen</option></select></label>
      <label>Zusammenfassung ohne Gesundheitsangaben <textarea name="summary" rows="3" maxlength="4000" required></textarea></label>`, 'Ergebnis speichern')) : ''}
    ${item.state === 'report' && !item.invoices.some((entry) => entry.outcome === 'paid') ? details('Rechnung prüfen', form('invoice', item.id, `<label>Rechnungsnummer <input name="number" maxlength="200" required></label>${amountField('amount', 'Betrag in EUR')}
      <p class="scope-note">Passt die Rechnung zum Auftrag, zahlt die App sofort.</p>`, 'Rechnung prüfen')) : ''}</article>`;
}

/** Fragen und, nur bei Medizin, Unterlagen aus der geöffneten Gesundheitsakte. */
export function commissionFields(data, field, file) {
  return `<fieldset class="choices"><legend>Fragen</legend>${Object.entries(data.questions[field] ?? {}).map(([code, text]) => `<label><input type="checkbox" name="questions" value="${escapeHtml(code)}"> ${escapeHtml(text)}</label>`).join('')}</fieldset>
    ${field === 'medical' ? file?.documents.length ? `<fieldset class="choices"><legend>Unterlagen für das Gutachten</legend>${file.documents.map((item) =>
    `<label><input type="checkbox" name="documents" value="${escapeHtml(item.id)}"> ${escapeHtml(item.file_name)}</label>`).join('')}</fieldset>` : '<p class="scope-note">Für Unterlagen zuerst die Gesundheitsakte dieses Teilschadens öffnen.</p>' : ''}`;
}

export function previewView(preview) {
  const shown = ([name, value]) => `<dt>${escapeHtml(preview.labels[name])}</dt><dd class="claim-text">${escapeHtml(Array.isArray(value) ? value.join(' ') : value)}</dd>`;
  return `<h3>Das erhält die Stelle</h3><dl>${Object.keys(preview.labels).map((name) => shown([name, preview.content[name]])).join('')}</dl>
    <p class="scope-note">Die App versendet nichts. Bitte den Auftrag auf einem sicheren Weg übergeben.</p><button type="button" class="primary-button" data-commission data-sha256="${escapeHtml(preview.sha256)}">So beauftragen</button>`;
}

export function claimView(data, user, management, file) {
  const mine = data.reviewer === user, insured = data.items.filter((item) => item.injury && item.insured), choices = (items) => items.map((item) => `<option value="${Number(item.position)}">${escapeHtml(`Nr. ${item.position}, ${item.label}`)}</option>`).join('');
  const notMine = `<p class="scope-note">${data.reviewer ? `Diesen Schaden prüft ${escapeHtml(data.reviewer)}.` : 'Noch niemand prüft diesen Schaden.'} Zum Bearbeiten den Schaden zuerst in Prüfung nehmen.</p>`;
  const injuries = data.items.filter((item) => item.injury).map((item) => healthPanel(item, data, user, management, file?.position === item.position ? file : null)).join('');
  return `<section class="detail-panel"><h2>${escapeHtml(`Schaden ${data.number}`)}</h2><p><a href="#/claims/${encodeURIComponent(data.id)}">Zur Schadenakte</a></p>
      ${list(data.items.map((item) => escapeHtml(`Nr. ${item.position}, ${item.label}: ${item.granted ?? '0.00'} EUR zugesagt, ${item.paid} EUR gezahlt${item.coverage_limit ? `, Leistungsgrenze ${item.coverage_limit} EUR` : ''}`)))}
      <p>${escapeHtml(`Leistungen mit Renten: ${data.total} EUR.`)}</p></section>
    <section class="detail-panel"><h2>Großschaden</h2>${data.blocked ? ALERT(data.blocked) : ''}
      <p>${escapeHtml(Number(data.approved) ? `Die Geschäftsleitung hat bis ${data.approved} EUR zugestimmt.` : `Über ${data.threshold} EUR stimmen vorher zwei Personen der Geschäftsleitung zu.`)}</p>
      ${list(data.large_losses.map((item) => escapeHtml(`Bis ${item.up_to} EUR, ${item.state_label}, vorgelegt von ${item.recorded_by}`)), '')}
      ${mine ? details('Der Geschäftsleitung vorlegen', form('large-loss', data.id, `${amountField('up_to', 'Leistungen zusammen bis, in EUR')}${reasonField('Begründung ohne Gesundheitsdaten', 4000)}`, 'Vorlegen')) : notMine}</section>
    <section class="detail-panel"><h2>Renten</h2><div class="application-list">${data.annuities.map((item) => annuityCard(item, { user, actuary: data.actuary, reviews: data.reviews })).join('') || '<p>Noch keine.</p>'}</div>
      ${mine && insured.length ? details('Rente festsetzen', form('annuity', data.id, `<label>Teilschaden <select name="position">${choices(insured)}</select></label>
        <label>Name der verletzten Person <input name="recipient_name" maxlength="200" required></label><label>IBAN <input name="iban" autocomplete="off" required></label>${amountField('monthly', 'Betrag im Monat')}
        <label>Beginn <input name="starts_on" type="date" required></label><label>Letzter Tag, falls befristet <input name="ends_on" type="date"></label>${reasonField('Begründung ohne Gesundheitsdaten')}
        <p class="scope-note">Gezahlt wird für je drei Monate im Voraus. Vorher bestätigt die Versicherungsmathematik die Rückstellung, und eine weitere Person gibt frei.</p>`, 'Rente festsetzen')) : ''}</section>
    <section class="detail-panel"><h2>Gutachten</h2><div class="application-list">${data.commissions.map((item) => commissionCard(item, data)).join('') || '<p>Noch keine.</p>'}</div>
      ${mine ? details('Gutachten beauftragen', `<form class="application-form" data-action="preview" data-target="${escapeHtml(data.id)}"><label>Teilschaden <select name="position">${choices(data.items)}</select></label>
        <label>Fachgebiet <select name="field">${options(data.fields)}</select></label><div data-questions>${commissionFields(data, Object.keys(data.fields)[0], file)}</div>
        <label>Sachverhalt ohne Namen und Gesundheitsangaben <textarea name="facts" rows="4" maxlength="4000" required></textarea></label>${amountField('fee', `Honorar in EUR, höchstens ${escapeHtml(data.max_fee)}`)}
        <label>Frist <input name="due_on" type="date" required></label><p class="scope-note">Eine Regel wählt die zugelassene Stelle.</p><button class="filter">Auftrag ansehen</button><div data-preview></div></form>`) : ''}</section>${injuries}`;
}

function healthPanel(item, data, user, management, file) {
  const target = `${data.id}/health/${Number(item.position)}`, members = item.file?.members ?? [];
  const member = item.file && (item.readable || management) ? details('Zuständige ändern', form('members', target, `<label>Person <select name="person">${people([...new Set([...data.staff, ...members])].filter((name) => item.readable || name !== user))}</select></label>
    <label>Entscheidung <select name="outcome"><option value="granted">Eintragen</option><option value="revoked">Entfernen</option></select></label><label>Begründung <input name="reason" maxlength="200" required></label>`, 'Speichern')) : '';
  const access = !item.file ? data.admitted && data.reviewer === user ? form('open-file', target, '<p>Noch keine Akte.</p>', 'Gesundheitsakte anlegen') : '<p>Noch keine Akte. Anlegen kann sie, wer zugelassen ist und den Schaden prüft.</p>'
    : `<p>${escapeHtml(`Angelegt am ${item.file.opened_on}. Zuständig: ${members.join(', ') || 'niemand'}.`)}</p>${item.readable && !file ? `<button type="button" class="primary-button" data-read="${Number(item.position)}">Akte öffnen</button><p class="scope-note">Jedes Öffnen wird gespeichert.</p>` : ''}
      ${item.readable ? '' : '<p class="scope-note">Nur Zuständige lesen den Inhalt.</p>'}`;
  return `<section class="detail-panel"><h2>${escapeHtml(`Gesundheitsakte zu Nr. ${item.position}`)}</h2>${access}${file ? fileView(file, data, target) : ''}${member}</section>`;
}

export function fileView(file, data, target) {
  const valid = file.consents.filter((item) => !item.problem);
  const path = `${BASE}/claims/${target}/documents`;
  return `<h3>Angaben</h3>${list(file.entries.map((item) => escapeHtml(`${item.kind_label}, ${dayOf(item.recorded_at)}, ${item.recorded_by}: ${item.content}`)))}
    ${details('Angabe ergänzen', form('entry', target, `<label>Art <select name="kind">${options(data.entries)}</select></label><label>Text <textarea name="content" rows="4" maxlength="4000" required></textarea></label>`, 'Speichern'))}
    <h3>Einwilligungen</h3>${list(file.consents.map((item) => `${escapeHtml(`${item.source}: ${data.scopes[item.scope]}, erteilt am ${item.given_on}${item.problem ? `. ${item.problem}` : ''}`)}
      ${item.ended_at ? '' : details('Widerruf erfassen', form('withdrawal', target, '<label>Wie ging der Widerruf ein? <input name="reason" maxlength="200" required></label>', 'Widerruf speichern', ` data-consent="${Number(item.id)}"`))}`))}
    ${details('Einwilligung erfassen', form('consent', target, `<p>${escapeHtml(file.notice)}</p><label>Arzt, Krankenhaus oder andere Stelle <input name="source" maxlength="200" required></label>
      <label>Umfang <select name="scope">${options(data.scopes)}</select></label><label>Über diese Rechte informiert am <input name="informed_on" type="date" required></label><label>Eingewilligt am <input name="given_on" type="date" required></label>`, 'Einwilligung speichern'))}
    <h3>Unterlagen</h3>${list(file.documents.map((item) => `<a href="${escapeHtml(`${path}/${item.id}`)}" download>${escapeHtml(item.file_name)}</a> ${escapeHtml(`${item.origin_label}, ${dayOf(item.recorded_at)}${item.released_for.length ? `, an ${item.released_for.join(', ')}` : ''}`)}`))}
    ${details('Unterlage speichern', form('upload', target, `<label>Herkunft <select name="consent"><option value="0">Von der verletzten Person selbst</option>${valid.map((item) => `<option value="${Number(item.id)}">${escapeHtml(item.source)}</option>`).join('')}</select></label>
      <label>Datei <input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" required></label>`, 'Datei speichern'))}`;
}

/** Pfad und Inhalt zu einem Formular. */
export function injuryRequest({ action, target, decision, consent }, values) {
  const text = (name) => (values.get(name) ?? '').trim(), money = (name) => text(name).replace(',', '.'), fields = (...names) => Object.fromEntries(names.map((name) => [name, text(name)]));
  const claim = `${BASE}/claims/${target}`, annuity = `${BASE}/annuities/${Number(target)}`, commission = `${BASE}/commissions/${Number(target)}`;
  const order = () => ({ position: Number(values.get('position')), ...fields('field', 'facts', 'due_on'), fee: money('fee'), questions: values.getAll('questions'), documents: values.getAll('documents') });
  return {
    'admit-staff': () => [`${BASE}/staff`, fields('person', 'outcome', 'reason')],
    'admit-expert': () => [`${BASE}/experts`, fields('name', 'field', 'contact', 'iban', 'qualification', 'independence', 'privacy')],
    'end-expert': () => [`${BASE}/experts/${Number(target)}/end`, fields('reason')],
    'large-loss': () => [`${claim}/large-loss`, { up_to: money('up_to'), ...fields('reason') }],
    annuity: () => [`${claim}/annuities`, { position: Number(values.get('position')), ...fields('recipient_name', 'iban', 'starts_on', 'reason'), monthly: money('monthly'), ends_on: text('ends_on') || null }],
    change: () => [`${annuity}/change`, { kind: 'change', ...fields('reason', 'iban', 'starts_on'), monthly: money('monthly'), ends_on: null }],
    end: () => [`${annuity}/change`, { kind: 'end', ...fields('reason', 'ends_on'), monthly: null, iban: null, starts_on: null }],
    reserve: () => [`${annuity}/reserve`, { amount: money('amount'), ...fields('note') }],
    decide: () => [`${annuity}/decision`, { decision_id: Number(decision), ...fields('outcome', 'reason') }],
    review: () => [`${annuity}/review`, fields('alive_on', 'outcome', 'reason', 'next_on')],
    result: () => [`${commission}/result`, { outcome: text('finding') ? 'report' : 'withdrawn', finding: text('finding') || null, ...fields('summary') }],
    invoice: () => [`${commission}/invoice`, { ...fields('number'), amount: money('amount') }],
    preview: () => [`${claim}/commissions/preview`, order()],
    commission: () => [`${claim}/commissions`, order()],
    'open-file': () => [claim, {}],
    entry: () => [`${claim}/entries`, fields('kind', 'content')],
    consent: () => [`${claim}/consents`, fields('scope', 'source', 'informed_on', 'given_on')],
    withdrawal: () => [`${claim}/withdrawal`, { consent_id: Number(consent), ...fields('reason') }],
    members: () => [`${claim}/members`, fields('person', 'outcome', 'reason')],
  }[action]();
}

export async function mountInjuries(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Große Schäden</h1><p>${id ? '<a href="#/injuries">Alle großen Schäden</a>' : 'Personenschäden, Renten, Großschäden und Sachverständige.'}</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  let shown, file = null;
  const read = async (position) => { file = (await request(`${BASE}/claims/${encodeURIComponent(id)}/health/${position}`)).file; };
  const load = async () => {
    if (!id) { content.innerHTML = overviewView(await request(BASE)); return; }
    const data = await request(`${BASE}/claims/${encodeURIComponent(id)}`);
    shown = data.claim;
    // Nach dem eigenen Ausscheiden aus der Akte verschwindet auch ihr Inhalt.
    if (file && !shown.items.some((item) => item.position === file.position && item.readable)) file = null;
    content.innerHTML = claimView(shown, data.user, data.can_decide, file);
  };
  const attempt = async (work, button, message = 'Gespeichert.') => {
    button.disabled = true;
    try { await work(); status.textContent = message; } catch (error) { status.textContent = error.message; button.disabled = false; }
    window.scrollTo(0, 0);
  };
  content.addEventListener('change', (event) => {
    const box = event.target.closest('form')?.querySelector('[data-questions]'), owner = event.target.form;
    if (!box) return;
    owner.querySelector('[data-preview]').innerHTML = ''; // Eine Vorschau gilt nur für genau diese Angaben.
    if (['field', 'position'].includes(event.target.name)) box.innerHTML = commissionFields(shown, owner.elements.field.value, file?.position === Number(owner.elements.position.value) ? file : null);
  });
  content.addEventListener('click', (event) => {
    const button = event.target.closest('[data-read], [data-commission]');
    if (!button) return;
    if (button.dataset.read) attempt(async () => { await read(Number(button.dataset.read)); await load(); }, button, 'Der Zugriff ist gespeichert.');
    else attempt(async () => {
      const owner = button.closest('form');
      const [path, body] = injuryRequest({ action: 'commission', target: owner.dataset.target }, new FormData(owner));
      await request(path, { ...body, sha256: button.dataset.sha256 });
      await load();
    }, button, 'Gutachten beauftragt. Die App versendet nichts.');
  });
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { dataset } = event.target, button = event.submitter ?? event.target.querySelector('button'), values = new FormData(event.target);
    if (dataset.action === 'preview') {
      button.disabled = true;
      try { event.target.querySelector('[data-preview]').innerHTML = previewView(await request(...injuryRequest(dataset, values))); status.textContent = ''; } catch (error) { status.textContent = error.message; window.scrollTo(0, 0); }
      button.disabled = false;
      return;
    }
    attempt(async () => {
      if (dataset.action === 'upload') await upload(`${BASE}/claims/${dataset.target}/documents/${Number(values.get('consent'))}`, values.get('file'));
      else await request(...injuryRequest(dataset, values));
      if (file && ['entry', 'consent', 'withdrawal', 'upload'].includes(dataset.action)) await read(file.position);
      await load();
    }, button);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
