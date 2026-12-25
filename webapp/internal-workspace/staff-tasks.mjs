/** Mitarbeiterbeteiligung: Wo Menschen in Prozessen mitwirken, was sich automatisieren lässt und was rechtlich zu klären ist. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { eventHref } from '../navigation.mjs';

const API = '/api/internal/staff-tasks';
const PAGE = '#/staff-tasks';
const SERIES = [['required', 'Nötig'], ['exception', 'Ausnahme'], ['channel', 'Ersatzweg'], ['none', 'Ohne Mitarbeitende']];
const href = (code) => `${PAGE}/${encodeURIComponent(code)}`;
const badge = (choice, kind) => `<span class="badge staff-${kind}-${escapeHtml(choice.id)}" title="${escapeHtml(choice.description)}">${escapeHtml(choice.label)}</span>`;
const total = (counts) => SERIES.reduce((sum, [code]) => sum + counts[code], 0);
const provisionLinks = (items) => items.map((item) => `<a href="#/legal/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}">${escapeHtml(item.label)}</a>`).join(', ');
const sourceLinks = (items) => items.map((item) => `<a href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a>`).join(', ');

/** Gestapelte Balken: Vorgänge je Bereich nach Beteiligung. Die Tabelle darunter nennt dieselben Zahlen. */
export function staffChart(areas) {
  const longest = Math.max(1, ...areas.map((area) => total(area.counts)));
  const rows = areas.map((area) => {
    const parts = SERIES.filter(([code]) => area.counts[code]);
    const text = parts.map(([code, label]) => `${label}: ${area.counts[code]}`).join(', ');
    return `<div class="staff-row"><span class="staff-name">${escapeHtml(area.label)}</span><div class="staff-track" role="img" aria-label="${escapeHtml(`${area.label}. ${text}`)}">
      <div class="staff-bar" style="width:${(total(area.counts) / longest) * 100}%">${parts.map(([code, label]) =>
        `<span class="staff-part staff-fill-${code}" style="flex-grow:${Number(area.counts[code])}" data-tip="${escapeHtml(`${label}: ${area.counts[code]} von ${total(area.counts)}`)}"></span>`).join('')}</div></div>
      <span class="staff-total">${total(area.counts)}</span></div>`;
  }).join('');
  return `<ul class="staff-legend">${SERIES.map(([code, label]) => `<li><i class="staff-fill-${code}"></i>${label}</li>`).join('')}</ul><div class="staff-chart">${rows}</div>
    <details><summary>Zahlen als Tabelle</summary><div class="db-scroll" tabindex="0" role="region" aria-label="Vorgänge je Bereich"><table><thead><tr><th>Bereich</th>${
      SERIES.map(([, label]) => `<th>${label}</th>`).join('')}</tr></thead><tbody>${areas.map((area) => `<tr><td>${escapeHtml(area.label)}</td>${
      SERIES.map(([code]) => `<td>${Number(area.counts[code])}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
}

const reviewCell = (review) => (!review ? 'Nicht nötig' : review.review_id
  ? `<a href="#/legal/pruefungen/${Number(review.review_id)}">${escapeHtml(review.state_label)}</a>` : escapeHtml(review.state_label));

export function taskTable(data, { role = '', verdict = '' } = {}) {
  const shown = data.tasks.filter((task) => (!role || task.role.id === role) && (!verdict || task.verdict.id === verdict));
  if (!shown.length) return '<p>Keine Aufgabe passt zur Auswahl.</p>';
  return `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Aufgaben mit Mitarbeitenden"><table><thead><tr><th>Aufgabe</th><th>Mitarbeitende</th><th>Automatisierung</th><th>Rechtslage (vorläufig)</th><th>Rechtsprüfung</th></tr></thead><tbody>${
    data.areas.map((area) => {
      const own = shown.filter((task) => task.area === area.id);
      return own.length ? `<tr><th colspan="5" scope="colgroup">${escapeHtml(area.label)}</th></tr>${own.map((task) => `<tr><td><a href="${href(task.code)}">${escapeHtml(task.title)}</a></td>
        <td>${badge(task.role, 'role')}</td><td>${badge(task.verdict, 'verdict')}</td><td>${badge(task.legal, 'legal')}</td><td>${reviewCell(task.review)}</td></tr>`).join('')}` : '';
    }).join('')}</tbody></table></div>`;
}

const select = (name, label, choices) => `<label>${label} <select name="${name}"><option value="">Alle</option>${choices.map((item) =>
  `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`).join('')}</select></label>`;
const meanings = (choices) => choices.map((item) => `<dt>${escapeHtml(item.label)}</dt><dd>${escapeHtml(item.description)}</dd>`).join('');

export function staffPage(data) {
  const count = (field, id) => data.tasks.filter((task) => task[field].id === id).length;
  const events = data.areas.reduce((sum, area) => sum + total(area.counts), 0), free = data.areas.reduce((sum, area) => sum + area.counts.none, 0);
  const missing = data.tasks.filter((task) => task.review?.orderable).length, next = data.tasks.filter((task) => task.recommended);
  return `<div class="page-heading"><h1>Mitarbeiterbeteiligung</h1><p>Bei ${count('role', 'required')} von ${data.tasks.length} Aufgaben geht es ohne Mitarbeitende nicht weiter.
      ${count('verdict', 'automate')} davon lassen sich mit festen Regeln automatisieren, ${count('verdict', 'partly')} weitere Aufgaben teilweise.</p></div>
    <section class="detail-panel"><h2>Beteiligung je Bereich</h2><p class="panel-copy">Umgesetzte Vorgänge aus dem Vorgangskatalog. ${free} von ${events} laufen ohne Mitarbeitende.</p>${staffChart(data.areas)}</section>
    <section class="detail-panel"><h2>Als Nächstes sinnvoll</h2><p class="panel-copy">Viel wiederkehrende Arbeit und keine offene Rechtsfrage.</p>${next.map((task) =>
      `<h3 class="step-subtitle"><a href="${href(task.code)}">${escapeHtml(task.title)}</a></h3><p>${escapeHtml(task.proposal)}</p>`).join('')}</section>
    <section class="detail-panel"><h2>Aufgaben</h2><form class="staff-filter" data-filter>${select('role', 'Mitarbeitende', data.roles)}${select('verdict', 'Automatisierung', data.verdicts)}</form>
      <div data-table>${taskTable(data)}</div><details><summary>Bedeutung der Einstufungen</summary><dl class="profile-properties">${meanings(data.roles)}${meanings(data.verdicts)}</dl></details></section>
    <section class="detail-panel"><h2>Rechtliche Leitplanken</h2><p class="panel-copy">${escapeHtml(data.notice)} Stand ${escapeHtml(dayOf(data.as_of))}.</p>${data.principles.map((item) =>
      `<h3 class="step-subtitle">${escapeHtml(item.title)}</h3><p>${escapeHtml(item.text)}</p><p class="panel-copy">${provisionLinks(item.provisions)}${item.sources.length ? `, ${sourceLinks(item.sources)}` : ''}</p>`).join('')}</section>
    ${missing ? `<section class="detail-panel"><h2>Rechtsprüfung beauftragen</h2><p>Für jede vorgeschlagene Automatisierung entsteht ein Prüfauftrag in der Rechtsdatenbank. Befunde gibt die Rolle „legal“ frei.</p>
      <button class="primary-button" type="button" data-order>${missing === 1 ? 'Einen Prüfauftrag' : `${missing} Prüfaufträge`} anlegen</button></section>` : ''}<p role="status" aria-live="polite"></p>`;
}

export function taskPage(data, code) {
  const task = data.tasks.find((item) => item.code === code);
  if (!task) return null;
  const area = data.areas.find((item) => item.id === task.area);
  return `<a class="back-link" href="${PAGE}">← Mitarbeiterbeteiligung</a><div class="page-heading"><div class="eyebrow">${escapeHtml(area.label)}</div><h1>${escapeHtml(task.title)}</h1>
      <p>${badge(task.role, 'role')} ${badge(task.verdict, 'verdict')} ${badge(task.legal, 'legal')}</p></div>
    <section class="detail-panel"><h2>Automatisierung</h2><dl class="profile-properties"><dt>Heute</dt><dd>${escapeHtml(task.today)}</dd><dt>Vorschlag</dt><dd>${escapeHtml(task.proposal)}</dd>
      <dt>Bleibt beim Menschen</dt><dd>${escapeHtml(task.stays)}</dd>${task.needs.length ? `<dt>Voraussetzungen</dt><dd>${task.needs.map(escapeHtml).join('<br>')}</dd>` : ''}</dl></section>
    <section class="detail-panel"><h2>Rechtseinschätzung</h2><p>${escapeHtml(task.legal_text)}</p><dl class="profile-properties"><dt>Vorschriften</dt><dd>${provisionLinks(task.provisions)}</dd>
      <dt>Rechtsprüfung</dt><dd>${reviewCell(task.review)}</dd></dl><p class="panel-copy">${escapeHtml(data.notice)}</p></section>
    <section class="detail-panel"><h2>Vorgänge</h2><ul class="responsibilities">${task.events.map((event) =>
      `<li><a href="/technik${escapeHtml(eventHref(event.code))}">${escapeHtml(event.label)}</a>${event.state === 'planned' ? ' (geplant)' : ''}</li>`).join('')}</ul></section>`;
}

export async function mountStaffTasks(root, id, setTitle) {
  root.innerHTML = '<div class="notice">Aufgaben werden geladen …</div>';
  try {
    const data = await request(API);
    if (!root.isConnected) return;
    if (id) {
      root.innerHTML = taskPage(data, id) || `<div class="notice">Aufgabe nicht gefunden. <a href="${PAGE}">Zur Übersicht</a></div>`;
      setTitle(root.querySelector('h1')?.textContent || 'Mitarbeiterbeteiligung');
      return;
    }
    root.innerHTML = staffPage(data);
    const filter = root.querySelector('[data-filter]');
    filter.addEventListener('change', () => { root.querySelector('[data-table]').innerHTML = taskTable(data, Object.fromEntries(new FormData(filter))); });
    root.querySelector('[data-order]')?.addEventListener('click', async ({ target }) => {
      target.disabled = true;
      try {
        const { created } = await request(`${API}/reviews`, {});
        await mountStaffTasks(root, id, setTitle);
        root.querySelector('[role="status"]').textContent = `${created.length} ${created.length === 1 ? 'Prüfauftrag' : 'Prüfaufträge'} angelegt.`;
      } catch (error) {
        root.querySelector('[role="status"]').textContent = error.message;
        target.disabled = false;
      }
      root.querySelector('[role="status"]').scrollIntoView({ block: 'nearest' });
    });
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
