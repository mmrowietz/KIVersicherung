/** Produktfreigabe: Stand des Verkaufs, Kennzahlen, Unterlagen, Stellungnahme, Vorlage und Verkaufsstopp. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/product-approval';
const percent = (value) => value === null ? 'keine Angabe' : `${(value * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`;
const list = (items) => `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`;
const checkText = (check) => `${check.met ? 'In Ordnung' : 'Hinweis'}: ${check.label}, ${check.actual}`;

export function dossierForm(item, { channels, texts, max_text: max }) {
  const hint = { excluded: item.excluded_draft, basis: '' };
  return `<form class="application-form" data-dossier data-product="${escapeHtml(item.product)}" data-version="${escapeHtml(item.version)}">
    <fieldset><legend>Vertriebsweg</legend>${Object.entries(channels).map(([code, label]) => `<label><input type="checkbox" name="channels" value="${escapeHtml(code)}" checked> ${escapeHtml(label)}</label>`).join('')}</fieldset>
    ${Object.entries(texts).map(([code, label]) => `<label>${escapeHtml(label)} <textarea name="${escapeHtml(code)}" rows="3" maxlength="${Number(max)}" required>${escapeHtml(hint[code] ?? '')}</textarea></label>${
    code === 'basis' && item.uses_age ? '<p><small>Der Beitrag hängt vom Alter ab. Das braucht eine anerkannte Kalkulation (§ 20 Abs. 2 AGG).</small></p>' : ''}`).join('')}
    <button class="primary-button">Unterlagen speichern</button></form>`;
}

export function versionCard(item, data) {
  const { release, stop } = item;
  const basis = stop ? `Angehalten am ${dayOf(stop.recorded_at)} von ${stop.recorded_by}. Grund: ${stop.reason}`
    : !release ? 'Es gibt keine Freigabe. Neue Angebote sind gesperrt.'
      : release.adopted ? `Am ${release.on} ohne Prüfung übernommen.` : `Freigegeben am ${release.on} mit den Unterlagen Nr. ${release.dossier_id}.`;
  return `<article class="application-card"><h3>${escapeHtml(`${item.name}, Tarif ${item.version}`)} <span class="badge">${escapeHtml(item.state_label)}</span></h3>
    <p>${escapeHtml(basis)}</p>
    ${item.review_on ? `<p>${escapeHtml(`Vertriebsweg: ${item.channels.map((code) => data.channels[code]).join(', ')}. Nächste Prüfung bis ${item.review_on}.`)}</p>` : ''}
    ${item.findings.length ? `<p><strong>Neue Prüfung nötig:</strong> ${escapeHtml(item.findings.map((entry) => `${entry.label} ${percent(entry.value)}`).join(', '))}</p>` : ''}
    <details><summary>Prüfung des Tarifs</summary>${list(item.tariff.map(checkText))}</details>
    <details><summary>Unterlagen für eine Freigabe schreiben</summary>${dossierForm(item, data)}</details>
    ${data.can_stop && !stop ? `<details><summary>Verkauf anhalten</summary><form class="application-form" data-stop data-product="${escapeHtml(item.product)}" data-version="${escapeHtml(item.version)}">
      <p>Wirkt sofort. Verträge und gespeicherte Angebote gelten weiter. Erst eine Freigabe mit neuen Unterlagen hebt den Stopp auf.</p>
      <label>Begründung <input name="reason" maxlength="200" required></label><button class="filter">Verkauf anhalten</button></form></details>` : ''}</article>`;
}

export function metricsPanel(metrics) {
  if (!metrics.length) return '<p>Noch keine. Der Tageslauf misst jeden Monat die letzten zwölf vollen Monate.</p>';
  return metrics.map((item) => `<h3>${escapeHtml(item.product_id)}, ${escapeHtml(item.period_start)} bis vor ${escapeHtml(item.period_end)}</h3><div class="db-scroll"><table>
    <thead><tr><th scope="col">Kennzahl</th><th scope="col">Wert</th><th scope="col">Grenze</th><th scope="col">Menge</th><th scope="col">Ergebnis</th></tr></thead>
    <tbody>${item.content.map((entry) => `<tr><td>${escapeHtml(entry.label)}</td><td>${percent(entry.value)}</td><td>${entry.code === 'loss_low' ? 'mindestens' : 'höchstens'} ${percent(entry.limit)}</td><td>${Number(entry.base)}</td>
      <td>${entry.deviating ? '<strong>Abweichung</strong>' : entry.base < entry.minimum ? `Zu wenige Fälle (ab ${Number(entry.minimum)})` : 'In Ordnung'}</td></tr>`).join('')}</tbody></table></div>`).join('');
}

export function dossierCard(item, { can_advise: canAdvise, user, opinions, texts, channels }) {
  const state = item.released ? 'Freigegeben' : item.resolution ? item.resolution.state_label : item.opinion ? 'Begutachtet' : 'Wartet auf Stellungnahme';
  const opinion = item.opinion ? `<p>${escapeHtml(`Stellungnahme von ${item.opinion.recorded_by}: ${opinions[item.opinion.outcome]}. ${item.opinion.text}`)}</p>`
    : canAdvise && item.recorded_by !== user ? `<form class="application-form" data-opinion="${item.id}"><label>Ergebnis <select name="outcome">${Object.entries(opinions).map(([code, label]) => `<option value="${escapeHtml(code)}">${escapeHtml(label)}</option>`).join('')}</select></label>
      <label>Ihre Stellungnahme <textarea name="text" rows="3" maxlength="800" required></textarea></label><button class="primary-button">Stellungnahme speichern</button></form>`
      : '<p>Stellung nimmt die bestellte Person für die Versicherungsmathematik. Sie darf die Unterlagen nicht selbst erstellt haben.</p>';
  return `<article class="application-card"><h3>${escapeHtml(`Nr. ${item.id}: Tarif ${item.version}`)} <span class="badge">${escapeHtml(state)}</span></h3>
    <p>${escapeHtml(`Gespeichert am ${dayOf(item.recorded_at)} von ${item.recorded_by}. Prüfsumme ${item.sha256.slice(0, 12)}.`)}</p>
    <details><summary>Unterlagen</summary><dl><dt>Vertriebsweg</dt><dd>${escapeHtml(item.content.channels.map((code) => channels[code]).join(', '))}</dd>
      ${Object.entries(texts).map(([code, label]) => `<dt>${escapeHtml(label)}</dt><dd class="claim-text">${escapeHtml(item.content[code])}</dd>`).join('')}
      <dt>Leistungen</dt><dd>${escapeHtml(item.facts.contents.map((content) => content.title).join(', '))}</dd></dl>${list(item.tariff.map(checkText))}</details>
    ${opinion}${item.opinion && !item.resolution ? `<form data-submit="${item.id}"><button class="filter">Der Geschäftsleitung vorlegen</button></form>` : ''}</article>`;
}

export function productApprovalView(data) {
  return `<section class="detail-panel"><h2>Tarife für Neuanträge</h2><div class="application-list">${data.versions.map((item) => versionCard(item, data)).join('')}</div></section>
    <section class="detail-panel"><h2>Kennzahlen</h2>${metricsPanel(data.metrics)}</section>
    <section class="detail-panel"><h2>Unterlagen</h2><p>Versicherungsmathematik: ${escapeHtml(data.actuary ?? 'nicht bestellt')}.</p><div class="application-list">${data.dossiers.map((item) => dossierCard(item, data)).join('') || '<p>Noch keine.</p>'}</div>
      <p>Abgestimmt wird unter <a href="#/governance">Leitung und Beschlüsse</a>.</p></section>`;
}

/** Pfad und Inhalt zu einem Formular. */
export function productApprovalRequest(dataset, values) {
  const text = (name) => values.get(name).trim();
  if (dataset.opinion) return [`${BASE}/dossiers/${Number(dataset.opinion)}/opinion`, { outcome: values.get('outcome'), text: text('text') }];
  if (dataset.submit) return [`${BASE}/dossiers/${Number(dataset.submit)}/submit`, {}];
  const key = { product: dataset.product, version: dataset.version };
  if (dataset.stop !== undefined) return [`${BASE}/stops`, { ...key, reason: text('reason') }];
  return [`${BASE}/dossiers`, { ...key, channels: values.getAll('channels'), ...Object.fromEntries(['target_market', 'excluded', 'basis', 'risks', 'tests'].map((name) => [name, text(name)])) }];
}

export async function mountProductApproval(root, user) {
  root.innerHTML = '<div class="page-heading"><h1>Produktfreigabe</h1><p>Ohne gültige Freigabe entsteht kein neues Angebot.</p></div><p role="status" aria-live="polite"></p><div data-content></div>';
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = productApprovalView({ ...await request(BASE), user }); };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button');
    button.disabled = true;
    try {
      await request(...productApprovalRequest(event.target.dataset, new FormData(event.target)));
      await load();
      status.textContent = 'Gespeichert.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
