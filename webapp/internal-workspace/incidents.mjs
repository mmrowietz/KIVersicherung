/** Vorfälle: melden, einstufen, Fristen verfolgen, Meldungen eintragen, Kunden unterrichten und abschließen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { momentOf } from '../shared/dates.mjs';

const BASE = '/api/internal/incidents';
const area = (name, label, hint = '') => `<label>${label} <textarea name="${name}" rows="3" maxlength="2000" required></textarea>${hint ? `<small>${hint}</small>` : ''}</label>`;
const LETTER = { what: 'Was ist passiert?', consequences: 'Welche Folgen sind möglich?', measures: 'Was haben wir getan?', advice: 'Was können Kunden tun?' };

/** Jetzt in deutscher Ortszeit für ein Eingabefeld mit Datum und Uhrzeit. */
export const localNow = (moment = new Date()) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin', dateStyle: 'short', timeStyle: 'short' }).format(moment).replace(' ', 'T');

export const dutyText = (duty) => `${duty.label} bis ${momentOf(duty.due_at)}${duty.overdue ? ' (überfällig)' : ''}`;

const dutyList = (duties) => `<ul>${duties.map((duty) => `<li>${duty.overdue ? '<strong>' : ''}${escapeHtml(dutyText(duty))}${duty.overdue ? '</strong>' : ''}<br><small>${escapeHtml(duty.basis)}</small></li>`).join('')}</ul>`;

export function incidentList({ open, closed, recent }) {
  const row = (item) => `<li><a href="#/incidents/${item.id}">${escapeHtml(`${item.number}: ${item.title}`)}</a> <span class="badge">${escapeHtml(item.state_label)}</span>${
    item.major ? ' <span class="badge">Schwerwiegend</span>' : ''}${item.duties.length ? dutyList(item.duties) : ''}</li>`;
  return `<section class="detail-panel"><h2>Offen</h2>${open.length ? `<ul>${open.map(row).join('')}</ul>` : '<p>Kein Vorfall ist offen.</p>'}</section>
    <section class="detail-panel"><h2>Vorfall melden</h2><p>Melden Sie auch einen Verdacht. Bitte keine Namen von Kunden eintragen.</p><form class="application-form" data-action="report">
      <label>Titel <input name="title" maxlength="160" required></label>${area('description', 'Was ist passiert?')}
      <label>Bekannt geworden <input name="known_at" type="datetime-local" value="${localNow()}" max="${localNow()}" required><small>Ab diesem Zeitpunkt laufen die Fristen.</small></label>
      <label>Eingetreten, soweit bekannt <input name="occurred_at" type="datetime-local" max="${localNow()}"></label><button class="primary-button">Vorfall melden</button></form></section>
    <section class="detail-panel"><h2>Abgeschlossen</h2>${closed.length ? `<ul>${closed.map(row).join('')}</ul>` : '<p>Noch kein Vorfall ist abgeschlossen.</p>'}
      <p>${recent} ${recent === 1 ? 'Vorfall' : 'Vorfälle'} in den letzten sechs Monaten. Haben mehrere dieselbe Ursache, sind sie zusammen einzustufen.</p></section>`;
}

export function assessmentForm(item) {
  const last = item.assessments.at(-1);
  return `<form class="application-form" data-action="assessments"><fieldset><legend>Was trifft zu?</legend>${item.criteria.map((entry) => `<label><input type="checkbox" name="criteria" value="${escapeHtml(entry.code)}"${
    last?.criteria.includes(entry.code) ? ' checked' : ''}> ${escapeHtml(entry.text)} <small>${escapeHtml(entry.provision)}</small></label>`).join('')}</fieldset>
    <p>Die Regel schlägt „schwerwiegend“ vor, wenn das erste Merkmal zutrifft oder das zweite und dazu zwei der nächsten sechs. Die Artikel stehen in der Verordnung (EU) 2024/1772.</p>
    <label>Ist der Vorfall schwerwiegend? <select name="major" required><option value="">Bitte wählen</option><option value="yes">Ja, an die Finanzaufsicht zu melden</option><option value="no">Nein</option></select></label>
    <label>Risiko für Betroffene <select name="risk" required><option value="">Bitte wählen</option>${Object.entries(item.risks).map(([code, label]) => `<option value="${code}">${escapeHtml(label)}</option>`).join('')}</select></label>
    ${area('reason', 'Begründung', 'Auch ohne Meldung bleibt sie als Nachweis gespeichert.')}<button class="primary-button">Einstufung speichern</button></form>`;
}

const reportForm = (report, due) => `<details${due ? ' open' : ''}><summary>${escapeHtml(report.label)} an: ${escapeHtml(report.authority)}</summary><form class="application-form" data-action="submissions" data-report="${escapeHtml(report.code)}">
  <p>Ergänzen Sie die markierten Stellen, senden Sie den Text an die Behörde und tragen Sie hier die Abgabe ein. Die App sendet nichts.</p>
  <label>Wortlaut <textarea name="content" rows="14" maxlength="8000" required>${escapeHtml(report.draft)}</textarea></label>
  <label>Abgegeben <input name="submitted_at" type="datetime-local" value="${localNow()}" max="${localNow()}" required></label>
  <label>Zeichen der Behörde <input name="reference" maxlength="160"></label>
  <label>Grund einer Verspätung <input name="late_reason" maxlength="2000"></label><button class="primary-button">Abgabe eintragen</button></form></details>`;

function noticeForms(item) {
  return `${item.can_notify ? `<section class="detail-panel"><h2>Kunden unterrichten</h2><form class="application-form" data-action="notices">
      <label>Kunden- oder Vertragsnummern, eine je Zeile <textarea name="numbers" rows="3"></textarea></label><label><input type="checkbox" name="all" value="yes"> Alle Kunden</label>
      ${Object.entries(LETTER).map(([name, label]) => area(name, label)).join('')}<button class="primary-button">Schreiben erstellen</button></form>` : ''}
    ${item.can_waive ? `<details><summary>Ohne Schreiben</summary><form class="application-form" data-action="waiver"><label>Grund <select name="ground">${item.waivers.map((entry) =>
    `<option value="${escapeHtml(entry.code)}">${escapeHtml(`${entry.text} (${entry.provision})`)}</option>`).join('')}</select></label>${area('reason', 'Begründung')}<button class="filter">Verzicht speichern</button></form></details>` : ''}${item.can_notify ? '</section>' : ''}`;
}

export function history(item) {
  const labels = { initial: 'Erstmeldung', intermediate: 'Zwischenmeldung', final: 'Abschlussmeldung', reclassification: 'Herabstufung', data_breach: 'Datenpanne' };
  const entries = [
    ...item.assessments.map((entry) => [entry, `Eingestuft: ${entry.major ? 'schwerwiegend' : 'nicht schwerwiegend'}, ${item.risks[entry.risk]}. ${entry.reason} Vorschlag der Regel: ${entry.proposed ? 'schwerwiegend' : 'nicht schwerwiegend'}. ${entry.proposal}`]),
    ...item.measures.map((entry) => [entry, `Maßnahme: ${entry.text}`]),
    ...item.submissions.map((entry) => [entry, `${labels[entry.report]} abgegeben am ${momentOf(entry.submitted_at)}${entry.reference ? `, Zeichen ${entry.reference}` : ''}${entry.late_reason ? `. Verspätet: ${entry.late_reason}` : ''}`, entry.content]),
    ...item.notices.map((entry) => [entry, entry.waiver ? `Kunden nicht unterrichtet: ${item.waivers.find((ground) => ground.code === entry.waiver).text}. ${entry.reason}` : 'Kunden unterrichtet', entry.waiver ? '' : Object.values(entry.content).join('\n')]),
    ...item.reminders.map((entry) => [entry, `Erinnerung ${entry.step} von 3, Frist ${momentOf(entry.due_at)}`]),
  ].sort((a, b) => a[0].recorded_at.localeCompare(b[0].recorded_at));
  return entries.length ? `<ul>${entries.map(([entry, text, more]) => `<li>${escapeHtml(`${momentOf(entry.recorded_at)}, ${entry.recorded_by}: ${text}`)}${
    more ? `<details><summary>Wortlaut</summary><p class="claim-text">${escapeHtml(more)}</p></details>` : ''}</li>`).join('')}</ul>` : '<p>Noch keine Einträge.</p>';
}

export function incidentView(item) {
  const due = new Set(item.duties.map((duty) => duty.code)), closed = item.state === 'closed';
  return `<p><a href="#/incidents">Alle Vorfälle</a></p><section class="detail-panel"><h2>${escapeHtml(`${item.number}: ${item.title}`)} <span class="badge">${escapeHtml(item.state_label)}</span></h2>
      <p class="claim-text">${escapeHtml(item.description)}</p><p>${escapeHtml(`Bekannt seit ${momentOf(item.known_at)}${item.occurred_at ? ` · eingetreten am ${momentOf(item.occurred_at)}` : ''} · erfasst von ${item.recorded_by}`)}</p>
      ${closed ? `<p>Abgeschlossen am ${escapeHtml(momentOf(item.closure.recorded_at))}: ${escapeHtml(item.closure.cause)}</p>` : `<h3>Als Nächstes</h3>${item.duties.length ? dutyList(item.duties) : '<p>Alle Meldungen sind erledigt.</p>'}
      <p>Beratung zum Datenschutz: ${item.officer ? escapeHtml(item.officer) : 'Die Funktion ist <a href="#/governance">nicht besetzt</a>.'}</p>`}
      ${item.recipients ? `<p>Unterrichtete Kunden: ${item.recipients}</p>` : ''}</section>
    ${closed ? '' : `${item.reports.length ? `<section class="detail-panel"><h2>Meldungen</h2>${item.reports.map((report) => reportForm(report, due.has(report.code))).join('')}</section>` : ''}${noticeForms(item)}
    <section class="detail-panel"><details${item.assessments.length ? '' : ' open'}><summary>${item.assessments.length ? 'Neu einstufen' : 'Einstufen'}</summary>${assessmentForm(item)}</details></section>
    <section class="detail-panel"><h2>Maßnahme festhalten</h2><form class="application-form" data-action="measures">${area('text', 'Was wurde getan?')}<button class="filter">Maßnahme speichern</button></form></section>
    ${item.assessments.length && !item.duties.length ? `<section class="detail-panel"><h2>Abschließen</h2><form class="application-form" data-action="closure">${area('cause', 'Ursache und was sie künftig verhindert')}<button class="primary-button">Vorfall abschließen</button></form></section>` : ''}`}
    <section class="detail-panel"><h2>Verlauf</h2>${history(item)}</section>`;
}

/** Pfad und Inhalt zu einem abgeschickten Formular. */
export function incidentRequest({ action, report }, id, values) {
  const text = (name) => values.get(name)?.trim() || null;
  if (action === 'report') return [BASE, { title: text('title'), description: text('description'), known_at: text('known_at'), occurred_at: text('occurred_at') }];
  const body = {
    assessments: () => ({ criteria: values.getAll('criteria'), major: values.get('major') === 'yes', risk: text('risk'), reason: text('reason') }),
    measures: () => ({ text: text('text') }),
    submissions: () => ({ report, submitted_at: text('submitted_at'), content: text('content'), reference: text('reference'), late_reason: text('late_reason') }),
    notices: () => ({ recipients: values.get('all') ? 'all' : (values.get('numbers') ?? '').split(/\s+/).filter(Boolean), ...Object.fromEntries(Object.keys(LETTER).map((name) => [name, text(name)])) }),
    waiver: () => ({ ground: text('ground'), reason: text('reason') }),
    closure: () => ({ cause: text('cause') }),
  }[action]();
  return [`${BASE}/${Number(id)}/${action}`, body];
}

const MESSAGES = { assessments: 'Einstufung gespeichert.', measures: 'Maßnahme gespeichert.', submissions: 'Abgabe eingetragen.', notices: 'Schreiben erstellt.', waiver: 'Verzicht gespeichert.', closure: 'Vorfall abgeschlossen.' };

export async function mountIncidents(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Vorfälle</h1><p>Störungen, Angriffe und Datenpannen mit ihren Meldefristen.</p></div><p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = id ? incidentView((await request(`${BASE}/${Number(id)}`)).incident) : incidentList(await request(BASE)); };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button'), { action } = event.target.dataset;
    button.disabled = true;
    try {
      const { incident } = await request(...incidentRequest(event.target.dataset, id, new FormData(event.target)));
      if (action === 'report') { location.hash = `#/incidents/${incident.id}`; return; }
      await load();
      status.textContent = MESSAGES[action];
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
