/** Register der Experimente: anlegen, freigeben, starten, abschalten und nach dem Ende auswerten. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/experiments';
const percent = (share) => `${(share * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`;
const points = (share) => `${share > 0 ? '+' : ''}${(share * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 })}`;
const LOG = { approval: 'Freigabe', start: 'Start', end: 'Ende', shutdown: 'Abschaltung', deletion: 'Einzelne Daten gelöscht' };
const field = (label, input) => `<label>${label} ${input}</label>`;
const reason = (name = 'reason', label = 'Begründung', length = 1000) => field(label, `<textarea name="${name}" rows="2" maxlength="${length}" required></textarea>`);

export function resultTable(item, metrics, findings) {
  const { evaluation } = item;
  if (!evaluation) return '';
  const label = (code) => item.groups.find((group) => group.code === code)?.label ?? code;
  const shown = [item.primary_metric, ...item.secondary_metrics];
  return `<h4>Auswertung vom ${escapeHtml(dayOf(evaluation.recorded_at))}: ${escapeHtml(findings[evaluation.finding])}</h4>
    <div class="db-scroll" tabindex="0" role="region" aria-label="Ergebnis je Gruppe"><table><thead><tr><th scope="col">Gruppe</th><th scope="col">Zugeteilt</th><th scope="col">Stelle gesehen</th>${
    shown.map((metric) => `<th scope="col">${escapeHtml(metrics[metric])}</th>`).join('')}</tr></thead><tbody>${Object.entries(evaluation.groups).map(([code, group]) =>
    `<tr><th scope="row">${escapeHtml(label(code))}</th><td>${Number(group.assigned)}</td><td>${Number(group.viewed)}</td>${shown.map((metric) =>
      `<td>${Number(group.hits[metric])}${group.assigned ? ` (${percent(group.hits[metric] / group.assigned)})` : ''}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    ${evaluation.comparisons.length ? `<ul>${evaluation.comparisons.map((entry) => `<li>${escapeHtml(`${entry.primary ? 'Hauptkennzahl' : 'Nebenkennzahl'} „${metrics[entry.metric]}“, ${label(entry.variant)}: ${points(entry.difference)} Prozentpunkte gegenüber dem Standard, Bandbreite ${points(entry.low)} bis ${points(entry.high)}`)}</li>`).join('')}</ul>` : ''}
    <p class="scope-note">Der Befund stützt sich nur auf die Hauptkennzahl und alle zugeteilten Kunden. Nötig waren ${Number(evaluation.needed_group)} Kunden je Gruppe. Regel: ${escapeHtml(evaluation.rule)}</p>`;
}

function actions(item, canRelease, username) {
  const id = Number(item.id), one = (path, title, button, more = '') => `<details><summary>${title}</summary><form class="application-form" data-claim="${id}/${path}">${reason()}${more}<button class="primary-button">${button}</button></form></details>`;
  if (item.state === 'draft') {
    if (item.log.some((entry) => entry.kind === 'approval' && entry.actor === username)) return '<p>Sie haben freigegeben. Es fehlt die Freigabe einer zweiten Person.</p>';
    return one('approvals', 'Freigeben', 'Freigabe speichern', canRelease ? reason('assessment', 'Rechtsgrundlage, Abwägung und Folgenabschätzung', 4000) : '');
  }
  const off = one('shutdown', 'Abschalten', 'Experiment abschalten');
  if (item.state === 'approved') return one('start', 'Starten', 'Experiment starten') + off;
  if (item.state === 'running') return off;
  return item.log.some((entry) => entry.kind === 'start') && !item.log.some((entry) => entry.kind === 'deletion')
    ? `<form class="application-form" data-claim="${id}/evaluations"><button class="primary-button">Auswerten</button></form>` : '';
}

export function experimentCard(item, { metrics, findings, can_release: canRelease, username }) {
  return `<article class="application-card"><h3>${escapeHtml(`Nr. ${item.id}, ${item.title}`)}</h3><p><strong>${escapeHtml(item.state_label)}</strong> · ${escapeHtml(item.element_label)}</p>
    <p>${escapeHtml(item.hypothesis)}</p>
    <ul>${item.groups.map((group) => `<li>${escapeHtml(group.label)}: ${Number(group.size)} Kunden</li>`).join('')}</ul>
    <p>Hauptkennzahl: ${escapeHtml(metrics[item.primary_metric])}, üblich ${percent(item.usual_share)}, bedeutsam ab ${percent(item.relevant_share)}. Nötig sind ${Number(item.min_group)} Kunden je Gruppe.${
    item.secondary_metrics.length ? ` Nebenkennzahlen: ${escapeHtml(item.secondary_metrics.map((metric) => metrics[metric]).join(', '))}.` : ''}<br>Laufzeit ${Number(item.days)} Tage. Abbruch: ${escapeHtml(item.stop_rule)}</p>
    ${item.log.length ? `<ul>${item.log.map((entry) => `<li>${escapeHtml(`${LOG[entry.kind]}${entry.legal ? ' (legal)' : ''} am ${dayOf(entry.recorded_at)}, ${entry.actor}: ${entry.reason}${entry.until ? `. Letzter Tag ${entry.until}` : ''}`)}</li>`).join('')}</ul>` : ''}
    ${resultTable(item, metrics, findings)}${actions(item, canRelease, username)}</article>`;
}

function createForm({ elements, metrics, limits }) {
  const choices = Object.entries(metrics);
  return `<form class="application-form" data-claim="add">${field('Titel', '<input name="title" maxlength="120" required>')}
    ${field('Stelle', `<select name="element" required>${elements.map((item) => `<option value="${escapeHtml(item.key)}">${escapeHtml(item.label)}</option>`).join('')}</select>`)}
    ${reason('hypothesis', 'Hypothese')}
    ${field('Hauptkennzahl', `<select name="primary_metric" required>${choices.map(([key, label]) => `<option value="${escapeHtml(key)}">${escapeHtml(label)}</option>`).join('')}</select>`)}
    ${choices.map(([key, label]) => `<label class="check"><input type="checkbox" name="secondary_metrics" value="${escapeHtml(key)}"> Nebenkennzahl: ${escapeHtml(label)}</label>`).join('')}
    ${field('Üblicher Anteil in Prozent', '<input name="usual_share" type="number" min="0.1" max="99.9" step="0.1" required>')}${field('Bedeutsam ab einem Anteil von Prozent', '<input name="relevant_share" type="number" min="0.1" max="99.9" step="0.1" required>')}
    ${field('Laufzeit in Tagen', `<input name="days" type="number" min="${Number(limits.shortest_days)}" max="${Number(limits.longest_days)}" required>`)}${reason('stop_rule', 'Abbruchregel')}
    <button class="primary-button">Experiment eintragen</button></form>`;
}

export const experimentBody = (form) => ({ ...Object.fromEntries(['title', 'element', 'hypothesis', 'primary_metric', 'stop_rule'].map((name) => [name, form.get(name)])),
  secondary_metrics: form.getAll('secondary_metrics').filter((metric) => metric !== form.get('primary_metric')), ...Object.fromEntries(['usual_share', 'relevant_share', 'days'].map((name) => [name, Number(form.get(name))])) });

export function experimentsView(state) {
  const { released, version } = state.catalogue;
  return `<section class="detail-panel"><h2>Schutzstufen</h2><p>${released ? escapeHtml(`Stand ${version}, freigegeben am ${dayOf(released.recorded_at)} von ${released.actor}.`)
    : `Der Stand ${escapeHtml(version)} ist nicht freigegeben. Bis dahin sind keine Experimente möglich.`}</p>${!released && state.can_release
    ? '<form class="application-form" data-claim="elements/release"><label class="check"><input type="checkbox" required> Ich habe die Schutzstufen im Elementkatalog geprüft.</label><button class="primary-button">Schutzstufen freigeben</button></form>' : ''}</section>
    <section class="detail-panel"><h2>Register</h2>${state.experiments.map((item) => experimentCard(item, state)).join('') || '<p>Noch kein Experiment eingetragen.</p>'}</section>
    ${released ? `<section class="detail-panel"><h2>Neues Experiment</h2><p class="scope-note">Alle Angaben stehen nach dem Speichern fest. Die nötige Gruppengröße berechnet die App aus den beiden Anteilen.</p>${createForm(state)}</section>` : ''}`;
}

export async function mountExperiments(root) {
  root.innerHTML = '<div class="page-heading"><h1>Experimente</h1><p>Darstellungen im Kundenportal vergleichen.</p></div><p role="status" class="form-status"></p><div data-content></div>';
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = experimentsView(await request(BASE)); };
  handleForms(root, status, async (action, form) => {
    if (action === 'add') await request(BASE, experimentBody(form));
    else await request(`${BASE}/${action}`, Object.fromEntries(form));
    await load();
    status.textContent = 'Gespeichert.';
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
