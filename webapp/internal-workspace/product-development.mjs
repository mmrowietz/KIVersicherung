/** Produktentwicklung: Leistungsideen an erzeugten Schäden prüfen und Preise je Leistung an künstlichen Tarifen schätzen. */
import { escapeHtml, handleForms, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/product-development';
const euro = (value) => `${Number(value).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} EUR`;
const whole = (value) => Number(value).toLocaleString('de-DE');
const percent = (share) => `${(share * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`;
const range = ({ low, high }) => `${euro(low)} bis ${euro(high)}`;
const table = (label, head, rows) => `<div class="db-scroll" tabindex="0" role="region" aria-label="${label}"><table><thead><tr>${head.map((text) =>
  `<th scope="col">${text}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const row = ([first, ...rest]) => `<tr><th scope="row">${first}</th>${rest.map((cell) => `<td>${cell}</td>`).join('')}</tr>`;
const number = (name, label, value, min, max) => `<label>${label} <input name="${name}" type="number" value="${value}" min="${min}" max="${max}" required></label>`;
/** Ohne einen Fall sagt die Rechnung nichts über die Bandbreite. */
const costs = (item) => (item.cases ? [whole(item.cases), euro(item.total), euro(item.per_year), `${range(item)}${item.few ? ' (wenige Fälle)' : ''}`] : ['0', '–', '–', 'Kein Fall, keine Bandbreite']);
const COSTS = ['Fälle', 'Summe', 'Je Vertrag und Jahr', 'Bandbreite (95 %)'];

const ideaText = (definition, features) => Object.entries(definition.requires).map(([key, values]) => {
  const feature = features.find((item) => item.key === key);
  return `${feature?.label ?? key}: ${values.map((code) => feature?.values.find((item) => item.code === code)?.label ?? code).join(' oder ')}`;
}).join(' · ');

export function simulationView(item, idea, { groups, few }) {
  const { result } = item, missing = Object.entries(result.missing);
  return `<article class="application-card"><h3>${escapeHtml(idea?.title ?? `Idee ${item.idea_id}`)}</h3>
    <p>Mehrkosten je Vertrag und Jahr: <strong>${euro(result.extra.per_year)}</strong>${result.extra.cases ? `, Bandbreite ${range(result.extra)}` : ''}.
      Wären alle offenen Fälle gedeckt, wären es ${euro(result.with_open.per_year)}.</p>
    ${table('Ergebnis der Auswertung', ['Gruppe', ...COSTS], Object.entries(groups).map(([key, label]) => row([escapeHtml(label), ...(key === 'unaffected' ? [whole(result.groups[key].cases), '–', '–', '–'] : costs(result.groups[key]))])))}
    ${missing.length ? `<p>Fehlende Angaben in offenen Fällen: ${missing.map(([label, count]) => `${escapeHtml(label)} (${whole(count)})`).join(', ')}.</p>` : ''}
    <details><summary>Heutige Kosten je Leistung</summary>${table('Kosten je führender Leistung', ['Leistung', ...COSTS], result.today.coverages.map((entry) => row([escapeHtml(entry.title), ...costs(entry)])))}
      <p>Ohne eindeutige Leistung: ${whole(result.today.unclear)} Schäden mit fehlenden Angaben, ${whole(result.today.uncovered)} ohne Deckung.</p></details>
    <ul>${result.limits.map((text) => `<li>${escapeHtml(text)}</li>`).join('')}</ul>
    <p class="scope-note">${whole(result.cases)} erzeugte Schäden aus ${whole(result.contract_years)} Vertragsjahren, Bestand Nr. ${Number(item.sample_id)}. Tarif ${escapeHtml(item.product_version)}, Regeln ${escapeHtml(item.ruleset)} und ${escapeHtml(item.assignment_ruleset)},
      ${escapeHtml(dayOf(item.recorded_at))}. „Wenige Fälle“ heißt unter ${Number(few)}.</p></article>`;
}

export function estimateView(item, { states }) {
  const { prices, replicas, tariffs, providers } = item.result, found = prices.filter((price) => price.price), hit = found.filter((price) => price.found).length;
  return `<article class="application-card"><h3>Schätzung zu Tarifen Nr. ${Number(item.sample_id)}</h3>
    <p>${hit} von ${found.length} vorgegebenen Preisen liegen in der Bandbreite.</p>
    ${table('Preis je Leistung', ['Leistung', 'Geschätzter Jahresbeitrag', 'Bandbreite (95 %)', 'Vorgegeben', 'Ergebnis'], prices.map((price) => row([escapeHtml(price.titles.join(' + ')),
      price.price ? euro(price.price) : '–', price.price ? range(price) : '–', euro(price.given), `${escapeHtml(states[price.state])}${price.price ? (price.found ? ', getroffen' : ', nicht getroffen') : ''}`])))}
    <p>Nachbau der Tarife: An Profilen, die der Nachbau nicht kannte, weicht er im Mittel um ${percent(replicas.mean)} und höchstens um ${percent(replicas.largest)} ab.</p>
    <details><summary>Abweichung je Tarif</summary>${table('Abweichung je Tarif', ['Tarif', 'Mittel', 'Größte'], replicas.tariffs.map((entry) => row([escapeHtml(`${entry.provider}, ${entry.tariff}`), percent(entry.mean), percent(entry.largest)])))}</details>
    <p class="scope-note">${whole(tariffs)} Tarife von ${whole(providers)} Anbietern am festen Profil: ${Number(item.profile.age)} Jahre, Single, Stadt. Verglichen werden nur Tarife desselben Anbieters. Regel ${escapeHtml(item.ruleset)}, ${escapeHtml(dayOf(item.recorded_at))}.</p></article>`;
}

function ideaForm({ features, exclusions }) {
  return `<form class="application-form" data-claim="ideas"><label>Titel <input name="title" minlength="3" maxlength="120" required></label>
    <p class="scope-note">Ohne Auswahl gilt ein Merkmal als beliebig. Mindestens ein Merkmal muss die Leistung eingrenzen.</p>
    ${features.map((feature) => `<fieldset><legend>${escapeHtml(feature.label)}</legend>${feature.values.map((value) =>
      `<label class="check"><input type="checkbox" name="${escapeHtml(feature.key)}" value="${escapeHtml(value.code)}"> ${escapeHtml(value.label)}</label>`).join('')}</fieldset>`).join('')}
    <fieldset><legend>Allgemeine Ausschlüsse, die nicht gelten sollen</legend>${exclusions.map((item) => `<label class="check"><input type="checkbox" name="lifts" value="${escapeHtml(item.id)}"> ${escapeHtml(item.text)}</label>`).join('')}</fieldset>
    <label>Höchstbetrag je Schaden in EUR (leer: ohne Grenze) <input name="limit" inputmode="decimal"></label><label>Selbstbehalt in EUR (leer: keiner) <input name="deductible" inputmode="decimal"></label>
    <button class="primary-button">Idee speichern</button></form>`;
}

const amount = (value) => String(value ?? '').trim().replace(',', '.') || null;
export const ideaBody = (form, features) => ({ title: form.get('title'), lifts: form.getAll('lifts'), limit: amount(form.get('limit')), deductible: amount(form.get('deductible')),
  requires: Object.fromEntries(features.map((feature) => [feature.key, form.getAll(feature.key)]).filter(([, values]) => values.length)) });

export function developmentView(data) {
  const { claims, ideas, simulations, tariffs, estimates } = data;
  return `<section class="detail-panel"><h2>1. Schäden erzeugen</h2><p>Gemeldete Schäden bleiben außen vor, bis die Rechtsprüfung das erlaubt.</p>
      ${claims.length ? `<ul>${claims.map((item) => `<li>Nr. ${Number(item.id)}: ${whole(item.cases)} Schäden aus ${whole(item.contracts)} Verträgen in ${whole(item.years)} Jahren, Startwert ${Number(item.seed)}</li>`).join('')}</ul>` : '<p>Noch keine Schäden erzeugt.</p>'}
      <form class="application-form" data-claim="claims">${number('contracts', 'Verträge', 10000, 100, 50000)}${number('years', 'Jahre', 5, 1, 10)}${number('seed', 'Startwert', 1, 1, 1000000)}<button class="primary-button">Schäden erzeugen</button></form></section>
    <section class="detail-panel"><h2>2. Leistungsideen</h2>${ideas.map((item) => `<article class="application-card"><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(ideaText(item.definition, data.features))}</p>
      <p>${item.definition.limit ? `Bis ${euro(item.definition.limit)}` : 'Ohne Grenze'}, ${item.definition.deductible ? `Selbstbehalt ${euro(item.definition.deductible)}` : 'kein Selbstbehalt'}${item.definition.lifts.length
        ? `. Aufgehoben: ${escapeHtml(item.definition.lifts.map((id) => data.exclusions.find((entry) => entry.id === id)?.text ?? id).join(' '))}` : ''}</p>${claims.length
        ? `<form class="application-form" data-claim="ideas/${Number(item.id)}/simulations"><label>Schäden <select name="sample_id">${claims.map((sample) => `<option value="${Number(sample.id)}">Nr. ${Number(sample.id)}, ${whole(sample.cases)} Schäden</option>`).join('')}</select></label><button class="primary-button">Auswerten</button></form>`
        : '<p>Zum Auswerten zuerst Schäden erzeugen.</p>'}</article>`).join('') || '<p>Noch keine Idee gespeichert.</p>'}
      <details${ideas.length ? '' : ' open'}><summary>Neue Idee</summary><p class="scope-note">Verglichen wird mit dem Tarif ${escapeHtml(data.product)}.</p>${ideaForm(data)}</details></section>
    <section class="detail-panel"><h2>3. Auswertungen</h2>${simulations.map((item) => simulationView(item, ideas.find((idea) => idea.id === item.idea_id), data)).join('') || '<p>Noch keine Auswertung.</p>'}</section>
    <section class="detail-panel"><h2>Preis je Leistung</h2><p>Das Verfahren wird an künstlichen Tarifen mit vorgegebenen Preisen geprüft. Marktpreise fehlen, bis eine Quelle für Beiträge freigegeben ist.</p>
      ${tariffs.map((item) => `<form class="application-form" data-claim="tariffs/${Number(item.id)}/estimates"><p>Nr. ${Number(item.id)}: ${whole(item.tariffs)} Tarife von ${whole(item.providers)} Anbietern, Startwert ${Number(item.seed)}</p><button class="primary-button">Preise schätzen</button></form>`).join('')}
      <form class="application-form" data-claim="tariffs">${number('providers', 'Anbieter', 12, 4, 40)}${number('seed', 'Startwert', 1, 1, 1000000)}<button class="primary-button">Tarife erzeugen</button></form>
      ${estimates.map((item) => estimateView(item, data)).join('')}</section>`;
}

export async function mountProductDevelopment(root) {
  root.innerHTML = '<div class="page-heading"><h1>Produktentwicklung</h1><p>Leistungsideen und Preise prüfen. Alle Schäden und Tarife auf dieser Seite sind erzeugt.</p></div><p role="status" class="form-status"></p><div data-content></div>';
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  let data;
  const load = async () => { data = await request(BASE); content.innerHTML = developmentView(data); };
  handleForms(root, status, async (action, form) => {
    await request(`${BASE}/${action}`, action === 'ideas' ? ideaBody(form, data.features) : Object.fromEntries([...form].map(([key, value]) => [key, Number(value)])));
    await load();
    status.textContent = 'Gespeichert.';
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
