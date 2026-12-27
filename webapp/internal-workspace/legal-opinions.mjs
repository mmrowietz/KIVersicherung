/** Gutachten zur Automatisierung: Übersicht mit Stufen je Bereich, Einzelansicht mit Belegen, Freigabe und Ablehnung. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { levelBadge } from '../shared/opinions.mjs';
import { eventHref } from '../navigation.mjs';
import { evidenceItem, reasonLines, stateBadge } from './legal-interpretations.mjs';

const API = '/api/internal/legal';
const PAGE = '#/legal/gutachten';
const OPEN = ['proposed', 'released', 'recheck'];
const NONE = { id: 'none', label: 'Noch kein Gutachten' };
const VERIFIED = '<span class="badge legal-unclear">KI-erstellt, nicht juristisch geprüft</span>';
const day = (value) => escapeHtml(dayOf(value));
const href = (code) => `${PAGE}/${encodeURIComponent(code)}`;
const technical = (code) => `/technik${eventHref(code)}`;
const provisionHref = (item) => `#/legal/${encodeURIComponent(item.act)}/${encodeURIComponent(item.key)}`;
const total = (counts) => Object.values(counts).reduce((sum, count) => sum + count, 0);
const option = (item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.label)}</option>`;

/** Absätze mit anwählbaren Belegnummern wie ``[2]``. */
export const cited = (text) => text.split('\n').filter((line) => line.trim()).map((line) => `<p>${escapeHtml(line).replace(/\[(\d+)\]/g,
  '<button class="opinion-mark" type="button" data-source="$1" aria-label="Beleg $1 anzeigen">[$1]</button>')}</p>`).join('');

export function opinionOverview({ written, planned }) {
  return `<section class="detail-panel"><h2>Gutachten zur Automatisierung</h2><p>${Number(written)} von ${Number(planned)} Gutachten übernommen. Sie klären, wo das Gesetz einen Menschen verlangt.</p>
    <p><a href="${PAGE}">Gutachten ansehen</a></p></section>`;
}

/** Gestapelte Balken: Vorgänge je Bereich nach Stufe. Die Tabelle darunter nennt dieselben Zahlen. */
export function levelChart(areas, levels) {
  const series = [...levels, NONE], longest = Math.max(1, ...areas.map((area) => total(area.counts)));
  const rows = areas.map((area) => {
    const parts = series.filter((item) => area.counts[item.id]), sum = total(area.counts);
    const text = parts.map((item) => `${item.label}: ${area.counts[item.id]}`).join(', ');
    return `<div class="staff-row"><span class="staff-name">${escapeHtml(area.label)}</span><div class="staff-track" role="img" aria-label="${escapeHtml(`${area.label}. ${text}`)}">
      <div class="staff-bar" style="width:${(sum / longest) * 100}%">${parts.map((item) =>
        `<span class="staff-part opinion-fill-${item.id}" style="flex-grow:${Number(area.counts[item.id])}" data-tip="${escapeHtml(`${item.label}: ${area.counts[item.id]} von ${sum}`)}"></span>`).join('')}</div></div>
      <span class="staff-total">${sum}</span></div>`;
  }).join('');
  return `<ul class="staff-legend">${series.map((item) => `<li><i class="opinion-fill-${item.id}"></i>${escapeHtml(item.label)}</li>`).join('')}</ul><div class="staff-chart">${rows}</div>
    <details><summary>Zahlen als Tabelle</summary><div class="db-scroll" tabindex="0" role="region" aria-label="Vorgänge je Bereich und Stufe"><table><thead><tr><th>Bereich</th>${
      series.map((item) => `<th>${escapeHtml(item.label)}</th>`).join('')}</tr></thead><tbody>${areas.map((area) => `<tr><td>${escapeHtml(area.label)}</td>${
      series.map((item) => `<td>${Number(area.counts[item.id])}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
}

export function opinionTable(data, { area = '', level = '', state = '', kind = '', query = '' } = {}) {
  const wanted = query.trim().toLowerCase();
  const shown = data.opinions.filter((item) => (!area || item.area === area) && (!kind || item.kind.id === kind) && (!state || item.state.id === state)
    && (!level || (level === 'none' ? !item.levels.length : item.levels.includes(level)))
    && (!wanted || [item.code, item.title, item.short_answer, ...item.events.map((event) => event.label)].some((text) => text.toLowerCase().includes(wanted))));
  if (!shown.length) return '<p>Kein Gutachten passt zur Auswahl.</p>';
  const labels = Object.fromEntries(data.levels.map((item) => [item.id, item]));
  return `<div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Gutachten"><table><thead><tr><th>Gutachten</th><th>Bereich</th><th>Beteiligung laut Gesetz</th><th>Stand</th></tr></thead><tbody>${
    Object.entries(data.kinds).map(([code, label]) => {
      const own = shown.filter((item) => item.kind.id === code);
      return own.length ? `<tr><th colspan="4" scope="colgroup">${escapeHtml(label)}</th></tr>${own.map((item) => `<tr><td><a href="${href(item.code)}">${escapeHtml(`${item.code} ${item.title}`)}</a>${
        item.short_answer ? `<br><span class="panel-copy">${escapeHtml(item.short_answer.replace(/ ?\[\d+\]/g, ''))}</span>` : ''}</td><td>${escapeHtml(data.area_labels[item.area])}</td>
        <td>${item.levels.map((id) => levelBadge(labels[id])).join(' ') || (code === 'basis' && item.short_answer ? 'Keine eigene Stufe' : '–')}</td><td>${stateBadge(item.state)}${item.waiting ? '<br>Neue Fassung wartet auf Freigabe' : ''}</td></tr>`).join('')}` : '';
    }).join('')}</tbody></table></div>`;
}

const select = (name, label, choices) => `<label>${label} <select name="${name}"><option value="">Alle</option>${choices.map(option).join('')}</select></label>`;

export function opinionsPage(data) {
  const written = data.opinions.filter((item) => item.recorded_at).length, blocked = data.opinions.filter((item) => item.obstacle);
  const states = [...new Map(data.opinions.map((item) => [item.state.id, item.state])).values()];
  const areas = Object.entries(data.area_labels).filter(([id]) => data.opinions.some((item) => item.area === id)).map(([id, label]) => ({ id, label }));
  return `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Gutachten zur Automatisierung</h1><p>Je Prozess: Wie viel menschliche Beteiligung verlangt das Gesetz? ${written} von ${data.opinions.length} Gutachten sind übernommen.</p>
      <p class="panel-copy">${escapeHtml(data.notice)}</p></div>
    <section class="detail-panel"><h2>Vorgänge je Bereich</h2><p class="panel-copy">Alle Vorgänge des Katalogs nach der Beteiligung, die das Gesetz laut Gutachten verlangt.</p>${levelChart(data.areas, data.levels)}</section>
    ${blocked.length ? `<section class="detail-panel"><h2>Nicht übernommen</h2><ul class="legal-cited">${blocked.map((item) => `<li><a href="${href(item.code)}">${escapeHtml(`${item.code} ${item.title}`)}</a>: ${escapeHtml(item.obstacle)}</li>`).join('')}</ul></section>` : ''}
    <section class="detail-panel"><h2>Gutachten</h2><form class="staff-filter" data-filter><label>Suche <input type="search" name="query" maxlength="100"></label>${select('area', 'Bereich', areas)}${
      select('level', 'Beteiligung', [...data.levels, NONE])}${select('state', 'Stand', states)}${select('kind', 'Art', Object.entries(data.kinds).map(([id, label]) => ({ id, label })))}</form>
      <div data-table aria-live="polite">${opinionTable(data)}</div><details><summary>Bedeutung der Stufen</summary><dl class="profile-properties">${data.levels.map((item) =>
        `<dt>${escapeHtml(item.label)}</dt><dd>${escapeHtml(item.description)}</dd>`).join('')}</dl></details></section>`;
}

function sourceItem(item) {
  const body = item.source === 'provision' ? `<li><strong>${escapeHtml(item.direction.label)}</strong>: <a href="${provisionHref(item)}">${escapeHtml(item.name)}</a><blockquote class="legal-quote">${
    item.quote.split('\n').map((line) => `<p>${escapeHtml(line)}</p>`).join('')}</blockquote></li>` : evidenceItem({ ...item, cites: true });
  return body.replace('<li>', `<li value="${Number(item.number)}" tabindex="-1" data-number="${Number(item.number)}">`);
}

function decision(item, canDecide) {
  if (!OPEN.includes(item.state.id)) return '';
  if (!canDecide) return '<p class="panel-copy">Freigabe und Ablehnung benötigen die Rolle legal.</p>';
  const release = item.state.id !== 'released' && !item.broken
    ? `<button class="primary-button" type="button" data-release="${Number(item.id)}">${item.state.id === 'recheck' ? 'Unverändert bestätigen' : 'Freigeben'}</button>` : '';
  return `${release}<details><summary>Ablehnen</summary><form class="application-form" data-reject="${Number(item.id)}"><label>Begründung <textarea name="reason" rows="2" minlength="10" maxlength="2000" required></textarea></label>
    <button class="secondary-button">Ablehnen</button></form></details>`;
}

const block = (title, text) => (text ? `<h3>${title}</h3>${cited(text)}` : '');

export function versionView(item, canDecide) {
  const decided = item.decisions.map((entry) => `${entry.outcome === 'released' ? 'Freigegeben' : 'Abgelehnt'} von ${escapeHtml(entry.actor)} am ${day(entry.recorded_at)}${entry.reason ? `: ${escapeHtml(entry.reason)}` : ''}`).join('. ');
  const ratings = item.ratings.map((entry) => `<tr><td>${entry.event ? `<a href="${technical(entry.event)}">${escapeHtml(entry.title)}</a>` : escapeHtml(entry.title)}</td><td>${levelBadge(entry.level)}</td><td>${cited(entry.reason)}<p class="panel-copy">${
    entry.provisions.map((part) => `<a href="${provisionHref(part)}">${escapeHtml(part.label)}</a>`).join(', ')}</p></td></tr>`).join('');
  return `<article class="detail-panel legal-text" data-version="${Number(item.id)}"><p>${stateBadge(item.state)} ${VERIFIED} <span class="badge">${escapeHtml(item.certainty.label)}</span></p>${reasonLines(item)}${
    item.reservation.length ? `<p><span class="badge legal-unclear">Unter Vorbehalt</span> Nicht freigegebene Grundlage: ${item.reservation.map(escapeHtml).join(', ')}.</p>` : ''}
    <h2>Kurzantwort</h2>${cited(item.short_answer)}${block('Frage', item.question)}${ratings ? `<h3>Beteiligung je Vorgang</h3><div class="db-scroll legal-table" tabindex="0" role="region" aria-label="Beteiligung je Vorgang"><table><thead><tr><th>Vorgang</th><th>Laut Gesetz</th><th>Begründung</th></tr></thead><tbody>${ratings}</tbody></table></div>` : ''}
    ${block('Mindestbeitrag des Menschen', item.minimum)}${block('Eigene Regeln ohne gesetzliche Pflicht', item.own_rules)}${block('Umsetzung', item.changes)}
    <details open><summary>Herleitung</summary>${block('Sachverhalt', item.facts)}${item.sections.map((part) => `<h3>${escapeHtml(part.title)}</h3>${cited(part.text)}<div class="opinion-result"><strong>Zwischenergebnis</strong>${cited(part.result)}</div>`).join('')}${
      block('Gegenargumente', item.counter)}${block('Offene Punkte', item.open_points)}${item.basis.length ? `<p>Baut auf: ${item.basis.map((part) => `<a href="${href(part.code)}">${escapeHtml(`${part.code} ${part.title}`)}</a>`).join(', ')}</p>` : ''}</details>
    <h3>Belege</h3><ol class="legal-cited">${item.sources.map(sourceItem).join('')}</ol>
    <p class="panel-copy">Erstellt von ${escapeHtml(item.actor)} (KI, ${escapeHtml(item.model)}, Regeln ${escapeHtml(item.ruleset)}), Rechtsstand ${day(item.written_on)}, übernommen am ${day(item.recorded_at)}.${decided ? ` ${decided}.` : ''}</p>${decision(item, canDecide)}</article>`;
}

export function opinionPage(data) {
  const open = data.versions.filter((item) => OPEN.includes(item.state.id)), visible = open.length ? open : data.versions.slice(0, 1);
  const rest = data.versions.filter((item) => !visible.includes(item));
  const empty = data.versions.length ? '' : `<section class="detail-panel"><h2>${escapeHtml(data.state.label)}</h2><p>${data.obstacle ? 'Der Text liegt vor, wurde aber nicht übernommen.' : 'Zu diesem Prozess liegt noch kein Text vor.'}</p>${
    data.start ? `<p>Ausgangspunkt der Prüfung: ${escapeHtml(data.start)}</p>` : ''}${data.events.length ? `<h3>Umfasste Vorgänge</h3><ul class="legal-cited">${data.events.map((event) =>
      `<li><a href="${technical(event.code)}">${escapeHtml(event.label)}</a>${event.state === 'planned' ? ' (geplant)' : ''}</li>`).join('')}</ul>` : ''}</section>`;
  return `<a class="back-link" href="${PAGE}">← Gutachten</a><div class="page-heading"><div class="eyebrow">${escapeHtml(`${data.kind.label} · ${data.area_label}`)}</div><h1>${escapeHtml(`${data.code} ${data.title}`)}</h1><p class="panel-copy">${escapeHtml(data.notice)}</p></div>
    ${data.obstacle ? `<div class="notice">Der aktuelle Text ist nicht übernommen: ${escapeHtml(data.obstacle)}</div>` : ''}${empty}${visible.map((item) => versionView(item, data.can_decide)).join('')}${
    rest.length ? `<details><summary>Frühere Fassungen (${rest.length})</summary>${rest.map((item) => versionView(item, false)).join('')}</details>` : ''}<p role="status"></p>`;
}

async function mountOne(root, code, setTitle, message = '') {
  const data = await request(`${API}/opinions/${encodeURIComponent(code)}`);
  if (!root.isConnected) return;
  root.innerHTML = opinionPage(data);
  setTitle(`${data.code} ${data.title}`);
  const status = root.querySelector(':scope > [role="status"]');
  status.textContent = message;
  const send = async (button, path, body, done) => {
    button.disabled = true;
    try { await request(path, body); await mountOne(root, code, setTitle, done); } catch (error) { status.textContent = error.message; button.disabled = false; }
  };
  root.querySelectorAll('[data-version]').forEach((version) => version.addEventListener('click', ({ target }) => {
    const { source, release } = target.dataset;
    if (source) { const item = version.querySelector(`[data-number="${source}"]`); item.scrollIntoView({ block: 'center' }); item.focus({ preventScroll: true }); }
    if (release) send(target, `${API}/opinion-versions/${release}/release`, { reasons: data.versions.find((item) => item.id === Number(release)).reasons }, 'Freigabe gespeichert.');
  }));
  root.querySelectorAll('[data-reject]').forEach((form) => form.addEventListener('submit', (event) => {
    event.preventDefault();
    send(form.querySelector('button'), `${API}/opinion-versions/${form.dataset.reject}/reject`, { reason: new FormData(form).get('reason') }, 'Ablehnung gespeichert.');
  }));
}

export async function mountOpinions(root, code, setTitle) {
  if (code) { await mountOne(root, code, setTitle); return; }
  const data = await request(`${API}/opinions`);
  if (!root.isConnected) return;
  root.innerHTML = opinionsPage(data);
  setTitle('Gutachten zur Automatisierung');
  const filter = root.querySelector('[data-filter]');
  filter.addEventListener('submit', (event) => event.preventDefault());
  filter.addEventListener('input', () => { root.querySelector('[data-table]').innerHTML = opinionTable(data, Object.fromEntries(new FormData(filter))); });
}
