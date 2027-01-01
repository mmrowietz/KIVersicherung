/** Leitung: Schlüsselfunktionen besetzen, Beschlüsse vorlegen und abstimmen, Anzeigen an Behörden eintragen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf, momentOf, today } from '../shared/dates.mjs';

const BASE = '/api/internal/governance';
const OUTCOMES = { approved: 'Zugestimmt', rejected: 'Abgelehnt' };
const names = (list) => list.map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('');

export function functionCard(item) {
  const term = (entry) => `${entry.person}${entry.deputy ? `, Vertretung ${entry.deputy}` : ''}, ab ${entry.starts_on}${entry.ends_on ? ` bis ${entry.ends_on}` : ''}`;
  const current = item.terms.find((entry) => entry.state === 'active'), planned = item.terms.filter((entry) => entry.state === 'planned'), former = item.terms.filter((entry) => entry.state === 'ended');
  return `<article class="application-card"><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.task)} <small>${escapeHtml(item.provisions)}</small></p>
    <p>${current ? escapeHtml(term(current)) : '<strong>Nicht besetzt</strong>'}</p>
    ${planned.map((entry) => `<p>Nächste Besetzung: ${escapeHtml(term(entry))}</p>`).join('')}
    ${item.problems.map((text) => `<p><strong>Widerspruch:</strong> ${escapeHtml(text)}</p>`).join('')}
    ${former.length ? `<details><summary>Frühere Besetzungen</summary><ul>${former.map((entry) => `<li>${escapeHtml(term(entry))}</li>`).join('')}</ul></details>` : ''}
    <details><summary>Wechsel vorlegen</summary>${item.candidates.length ? `<form class="application-form" data-appoint="${escapeHtml(item.code)}">
      <label>Person <select name="person" required><option value="">Bitte wählen</option>${names(item.candidates)}</select></label>
      <label>Vertretung <select name="deputy"><option value="">Keine</option>${names(item.candidates)}</select></label>
      <label>Beginn <input name="starts_on" type="date" value="${today()}" min="${today()}" required></label>
      <label>Nachweis der Eignung <textarea name="content" rows="3" maxlength="4000" required></textarea></label>
      <button class="primary-button">Besetzung vorlegen</button></form>` : '<p>Kein Konto hat passende Rollen. Die Kontenverwaltung kann eines anlegen.</p>'}
      ${current || planned.length ? `<form class="application-form" data-dismiss="${escapeHtml(item.code)}"><label>Abberufung zum <input name="starts_on" type="date" value="${today()}" min="${today()}" required></label>
        <label>Gründe <textarea name="content" rows="2" maxlength="4000" required></textarea></label><button class="filter">Abberufung vorlegen</button></form>` : ''}</details></article>`;
}

const detailText = ({ person, deputy, starts_on: start }) => `${person}${deputy ? `, Vertretung ${deputy}` : ''}, ab ${start}`;

export function resolutionCard(item, { kinds, functions, can_decide: canDecide, user }) {
  const staffing = kinds.find((kind) => kind.code === item.kind)?.staffing, role = functions.find((entry) => entry.code === item.details.function);
  const own = staffing && [item.details.person, item.details.deputy].includes(user), voted = item.votes.some((vote) => vote.recorded_by === user);
  const form = item.state !== 'open' ? '' : !canDecide ? '<p>Es stimmt die Geschäftsleitung ab.</p>' : own ? '<p>Über Ihre eigene Besetzung stimmen Sie nicht ab.</p>'
    : voted ? '<p>Sie haben zugestimmt. Es fehlt eine zweite Person der Geschäftsleitung.</p>'
      : `<form class="application-form" data-vote="${item.id}"><label>Begründung <input name="reason" maxlength="200"></label>
        <button class="primary-button" value="approved">Zustimmen</button> <button class="filter" value="rejected">Ablehnen</button><p><small>Für eine Ablehnung ist die Begründung Pflicht.</small></p></form>`;
  const notice = !staffing || item.state !== 'adopted' ? '' : item.notice
    ? `<p>Angezeigt am ${escapeHtml(item.notice.submitted_on)}${item.notice.reference ? `, Zeichen ${escapeHtml(item.notice.reference)}` : ''}.</p>`
    : `<form class="application-form" data-notice="${item.id}"><p>Dieser Wechsel ist noch anzuzeigen: ${escapeHtml(role.authority)} (${escapeHtml(role.notice)}). Die App sendet nichts.</p>
      <label>Angezeigt am <input name="submitted_on" type="date" value="${today()}" max="${today()}" required></label>
      <label>Zeichen der Behörde <input name="reference" maxlength="200"></label><button class="primary-button">Anzeige eintragen</button></form>`;
  return `<article class="application-card"><h3>${escapeHtml(item.title)} <span class="badge">${escapeHtml(item.state_label)}</span></h3>
    <p>${escapeHtml(`${item.kind_label} (${item.provisions}) · vorgelegt am ${dayOf(item.recorded_at)} von ${item.recorded_by}`)}</p>
    ${staffing ? `<p>${escapeHtml(detailText(item.details))}</p>` : ''}<p class="claim-text">${escapeHtml(item.content)}</p>
    ${item.votes.length ? `<ul>${item.votes.map((vote) => `<li>${escapeHtml(`${OUTCOMES[vote.outcome]}: ${vote.recorded_by}, ${momentOf(vote.recorded_at)}${vote.reason ? `. ${vote.reason}` : ''}`)}</li>`).join('')}</ul>` : ''}
    ${form}${notice}</article>`;
}

export function governanceView(data) {
  const waiting = data.resolutions.filter((item) => item.state === 'open' || item.state === 'adopted' && !item.notice && data.kinds.find((kind) => kind.code === item.kind)?.staffing);
  const done = data.resolutions.filter((item) => !waiting.includes(item)), cards = (items) => items.map((item) => resolutionCard(item, data)).join('');
  return `<section class="detail-panel"><h2>Offen</h2>${cards(waiting) || '<p>Kein Beschluss wartet.</p>'}</section>
    <section class="detail-panel"><h2>Schlüsselfunktionen</h2><div class="application-list">${data.functions.map(functionCard).join('')}</div></section>
    <section class="detail-panel"><h2>Beschluss vorlegen</h2><form class="application-form" data-propose>
      <label>Art <select name="kind">${data.kinds.filter((kind) => !kind.staffing && !['privacy', 'product'].includes(kind.code)).map((kind) => `<option value="${escapeHtml(kind.code)}">${escapeHtml(`${kind.label} (${kind.provisions})`)}</option>`).join('')}</select></label>
      <label>Titel <input name="title" maxlength="160" required></label><label>Wortlaut <textarea name="content" rows="5" maxlength="4000" required></textarea></label>
      <button class="primary-button">Zur Abstimmung vorlegen</button></form>
      <p>Eigene Abläufe haben: ${data.elsewhere.map((item) => `<a href="${escapeHtml(item.href)}">${escapeHtml(item.title)}</a>`).join(', ')}.</p></section>
    ${done.length ? `<section class="detail-panel"><details><summary>Entschiedene Beschlüsse (${done.length})</summary>${cards(done)}</details></section>` : ''}`;
}

/** Pfad und Inhalt zu einem abgeschickten Formular. */
export function governanceRequest(dataset, values, choice) {
  const text = (name) => values.get(name)?.trim() || null;
  if (dataset.vote) return [`${BASE}/resolutions/${Number(dataset.vote)}/vote`, { outcome: choice, reason: text('reason') }];
  if (dataset.notice) return [`${BASE}/resolutions/${Number(dataset.notice)}/notice`, { submitted_on: text('submitted_on'), reference: text('reference') }];
  const common = { content: text('content') };
  if (dataset.appoint) return [`${BASE}/resolutions`, { kind: 'appointment', function: dataset.appoint, person: text('person'), deputy: text('deputy'), starts_on: text('starts_on'), ...common }];
  if (dataset.dismiss) return [`${BASE}/resolutions`, { kind: 'dismissal', function: dataset.dismiss, starts_on: text('starts_on'), ...common }];
  return [`${BASE}/resolutions`, { kind: text('kind'), title: text('title'), ...common }];
}

export async function mountGovernance(root, user) {
  root.innerHTML = `<div class="page-heading"><h1>Leitung und Beschlüsse</h1><p>Wesentliche Entscheidungen und die verantwortlichen Personen des Unternehmens.</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = governanceView({ ...await request(BASE), user }); };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const buttons = event.target.querySelectorAll('button');
    const call = governanceRequest(event.target.dataset, new FormData(event.target), event.submitter?.value);
    buttons.forEach((button) => { button.disabled = true; });
    try {
      const { resolution } = await request(...call);
      await load();
      status.textContent = `${resolution.title}: ${resolution.state_label}.`;
    } catch (error) {
      status.textContent = error.message;
      buttons.forEach((button) => { button.disabled = false; });
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
