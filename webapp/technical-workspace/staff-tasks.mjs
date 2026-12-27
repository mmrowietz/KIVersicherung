/** Mitarbeiterbeteiligung: Wo Menschen in Prozessen mitwirken, was sich automatisieren lässt und was rechtlich zu klären ist. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { loadOpinions, ratingText, settled } from '../shared/opinions.mjs';
import { eventHref } from '../navigation.mjs';

const API = '/api/technical/staff-tasks';
const LEGAL = '/intern#/legal';  // Die Rechtsdatenbank gehört zur internen Steuerung.
const PAGE = '#/staff-tasks';
const SERIES = [['required', 'Nötig'], ['exception', 'Ausnahme'], ['channel', 'Ersatzweg'], ['none', 'Ohne Mitarbeitende']];
const href = (code) => `${PAGE}/${encodeURIComponent(code)}`;
const badge = (choice, kind) => `<span class="badge staff-${kind}-${escapeHtml(choice.id)}" title="${escapeHtml(choice.description)}">${escapeHtml(choice.label)}</span>`;
const dutyBadge = (duty) => badge({ ...duty, label: `Rechtlicher Zwang: ${duty.label}` }, 'duty');
const total = (counts) => SERIES.reduce((sum, [code]) => sum + counts[code], 0);
const provisionLinks = (items) => items.map((item) => `<a href="${LEGAL}/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}">${escapeHtml(item.label)}</a>`).join(', ');
const sourceLinks = (items) => items.map((item) => `<a href="${escapeHtml(item.href.replace(/^#\/legal/, LEGAL))}">${escapeHtml(item.label)}</a>`).join(', ');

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
  ? `<a href="${LEGAL}/pruefungen/${Number(review.review_id)}">${escapeHtml(review.state_label)}</a>` : escapeHtml(review.state_label));

export function taskTable(data, { role = '', verdict = '', duty = '' } = {}) {
  const shown = data.tasks.filter((task) => (!role || task.role.id === role) && (!verdict || task.verdict.id === verdict) && (!duty || task.duty.id === duty));
  if (!shown.length) return '<p>Keine Aufgabe passt zur Auswahl.</p>';
  return `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Aufgaben mit Mitarbeitenden"><table><thead><tr><th>Aufgabe</th><th>Mitarbeitende</th><th>Rechtlicher Zwang (vorläufig)</th><th>Automatisierung</th><th>Rechtslage (vorläufig)</th><th>Rechtsprüfung</th></tr></thead><tbody>${
    data.areas.map((area) => {
      const own = shown.filter((task) => task.area === area.id);
      return own.length ? `<tr><th colspan="6" scope="colgroup">${escapeHtml(area.label)}</th></tr>${own.map((task) => `<tr><td><a href="${href(task.code)}">${escapeHtml(task.title)}</a></td>
        <td>${badge(task.role, 'role')}</td><td>${badge(task.duty, 'duty')}</td><td>${badge(task.verdict, 'verdict')}</td><td>${badge(task.legal, 'legal')}</td><td>${reviewCell(task.review)}</td></tr>`).join('')}` : '';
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
      ${count('verdict', 'automate')} davon lassen sich mit festen Regeln automatisieren, ${count('verdict', 'partly')} weitere Aufgaben teilweise.</p>
      <p>Ein Gesetz verlangt eine Person nach vorläufiger Einschätzung bei ${count('duty', 'required')} Aufgaben immer und bei ${count('duty', 'cases')} in bestimmten Fällen. Bei ${count('duty', 'open')} Aufgaben ist das ungeklärt, bei ${count('duty', 'none')} ist kein Zwang erkannt.</p></div>
    <section class="detail-panel"><h2>Beteiligung je Bereich</h2><p class="panel-copy">Umgesetzte Vorgänge aus dem Vorgangskatalog. ${free} von ${events} laufen ohne Mitarbeitende.</p>${staffChart(data.areas)}</section>
    <section class="detail-panel"><h2>Als Nächstes sinnvoll</h2><p class="panel-copy">Viel wiederkehrende Arbeit und keine offene Rechtsfrage.</p>${next.map((task) =>
      `<h3 class="step-subtitle"><a href="${href(task.code)}">${escapeHtml(task.title)}</a></h3><p>${escapeHtml(task.proposal)}</p>`).join('')}</section>
    <section class="detail-panel"><h2>Aufgaben</h2><form class="staff-filter" data-filter>${select('role', 'Mitarbeitende', data.roles)}${select('duty', 'Rechtlicher Zwang', data.duties)}${select('verdict', 'Automatisierung', data.verdicts)}</form>
      <div data-table>${taskTable(data)}</div><details><summary>Bedeutung der Einstufungen</summary><dl class="profile-properties">${meanings(data.roles)}${meanings(data.verdicts)}</dl><h3 class="step-subtitle">Rechtlicher Zwang</h3><dl class="profile-properties">${meanings(data.duties)}</dl></details></section>
    <section class="detail-panel"><h2>Rechtliche Leitplanken</h2><p>Ausführliche Begründungen je Prozess stehen in den <a href="${LEGAL}/gutachten">Gutachten zur Automatisierung</a>.</p><p class="panel-copy">${escapeHtml(data.notice)} Stand ${escapeHtml(dayOf(data.as_of))}.</p>${data.principles.map((item) =>
      `<h3 class="step-subtitle">${escapeHtml(item.title)}</h3><p>${escapeHtml(item.text)}</p><p class="panel-copy">${provisionLinks(item.provisions)}${item.sources.length ? `, ${sourceLinks(item.sources)}` : ''}</p>`).join('')}</section>
    ${missing ? `<section class="detail-panel"><h2>Rechtsprüfung</h2><p>${missing === 1 ? 'Ein Prüfauftrag fehlt oder ist' : `${missing} Prüfaufträge fehlen oder sind`} veraltet. Anlegen lassen sie sich in der internen Steuerung unter <a href="${LEGAL}/pruefungen">Prüfaufträge</a>.</p></section>` : ''}`;
}

export function taskPage(data, code, opinions = null) {
  const task = data.tasks.find((item) => item.code === code);
  if (!task) return null;
  const area = data.areas.find((item) => item.id === task.area), final = settled(opinions, task.events.map((event) => event.code));
  return `<a class="back-link" href="${PAGE}">← Mitarbeiterbeteiligung</a><div class="page-heading"><div class="eyebrow">${escapeHtml(area.label)}</div><h1>${escapeHtml(task.title)}</h1>
      <p>${badge(task.role, 'role')} ${dutyBadge(task.duty)} ${badge(task.verdict, 'verdict')} ${badge(task.legal, 'legal')}</p></div>
    <section class="detail-panel"><h2>Gutachten</h2><p class="panel-copy">${final ? 'Alle Vorgänge sind durch freigegebene Gutachten eingestuft. Sie gehen der vorläufigen Einschätzung vor.'
      : 'Bis ein Gutachten freigegeben ist, gilt die vorläufige Einschätzung unten.'}</p><ul class="legal-cited">${task.events.map((event) => `<li>${escapeHtml(event.label)}: ${ratingText(opinions, event.code)}</li>`).join('')}</ul></section>
    <section class="detail-panel"><h2>Rechtlicher Zwang${final ? ' (frühere Einschätzung)' : ''}</h2><p><strong>${escapeHtml(task.duty.label)}.</strong> ${escapeHtml(task.duty.text)}</p>${task.duty.provisions.length
      ? `<p class="panel-copy">${provisionLinks(task.duty.provisions)}</p>` : ''}<p class="panel-copy">${escapeHtml(data.notice)}</p></section>
    <section class="detail-panel"><h2>Automatisierung</h2><dl class="profile-properties"><dt>Heute</dt><dd>${escapeHtml(task.today)}</dd><dt>Vorschlag</dt><dd>${escapeHtml(task.proposal)}</dd>
      <dt>Bleibt beim Menschen</dt><dd>${escapeHtml(task.stays)}</dd>${task.needs.length ? `<dt>Voraussetzungen</dt><dd>${task.needs.map(escapeHtml).join('<br>')}</dd>` : ''}</dl></section>
    <section class="detail-panel"><h2>Rechtseinschätzung</h2><p>${escapeHtml(task.legal_text)}</p><dl class="profile-properties"><dt>Vorschriften</dt><dd>${provisionLinks(task.provisions)}</dd>
      <dt>Rechtsprüfung</dt><dd>${reviewCell(task.review)}</dd></dl><p class="panel-copy">${escapeHtml(data.notice)}</p></section>
    <section class="detail-panel"><h2>Vorgänge</h2><ul class="responsibilities">${task.events.map((event) =>
      `<li><a href="${escapeHtml(eventHref(event.code))}">${escapeHtml(event.label)}</a>${event.state === 'planned' ? ' (geplant)' : ''}</li>`).join('')}</ul></section>`;
}

export async function mountStaffTasks(root, id, setTitle) {
  root.innerHTML = '<div class="notice">Aufgaben werden geladen …</div>';
  try {
    const [data, opinions] = await Promise.all([request(API), id ? loadOpinions() : null]);
    if (!root.isConnected) return;
    if (id) {
      root.innerHTML = taskPage(data, id, opinions) || `<div class="notice">Aufgabe nicht gefunden. <a href="${PAGE}">Zur Übersicht</a></div>`;
      setTitle(root.querySelector('h1')?.textContent || 'Mitarbeiterbeteiligung');
      return;
    }
    root.innerHTML = staffPage(data);
    const filter = root.querySelector('[data-filter]');
    filter.addEventListener('change', () => { root.querySelector('[data-table]').innerHTML = taskTable(data, Object.fromEntries(new FormData(filter))); });
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
