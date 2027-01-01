/** Datenschutz-Nachweise: Verzeichnis, Löschplan, Folgenabschätzung mit Rat und Bestätigung. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const BASE = '/api/internal/data-protection';
const table = (heads, rows) => `<div class="db-scroll"><table><thead><tr>${heads.map((head) => `<th scope="col">${escapeHtml(head)}</th>`).join('')}</tr></thead>
  <tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell ?? ''))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

export function registerPanel({ register, register_current: current }) {
  const rows = register.activities.map((item) => [item.title, item.purpose, item.basis, item.persons.join(', '), item.data.join(', '), item.recipients]);
  const deletion = register.activities.map((item) => [item.title, item.retention, item.provision, item.automatic ? 'Von der App umgesetzt' : 'Noch von Hand']);
  return `<section class="detail-panel"><h2>Verzeichnis der Verarbeitungen</h2><p>${escapeHtml(register.controller)} Datenschutz: ${escapeHtml(register.officer ?? 'nicht bestellt')}.</p>
    <p>Schutz: ${escapeHtml(register.measures.join(', '))}.</p>
    <p>${current ? 'Die bestätigte Fassung stimmt mit dem Stand überein.' : 'Der Stand ist noch nicht bestätigt.'}</p>
    <details><summary>Verarbeitungen (${rows.length})</summary>${table(['Verarbeitung', 'Zweck', 'Grundlage', 'Betroffene', 'Daten', 'Empfänger'], rows)}</details>
    <details><summary>Löschplan (${deletion.length})</summary>${table(['Daten', 'Frist', 'Vorschrift', 'Löschung'], deletion)}</details>
    <button class="filter" data-save="register">Diese Fassung speichern</button></section>`;
}

export function assessmentPanel({ draft, required, documents }) {
  const confirmed = documents.find((item) => item.subject === 'assessment' && item.confirmed);
  return `<section class="detail-panel"><h2>Folgenabschätzung</h2>
    <p>${confirmed ? `Bestätigt ist Fassung ${confirmed.id}.` : 'Es gibt keine bestätigte Fassung.'}
    ${required && !confirmed ? '<strong>Automatische Entscheidungen laufen in diesem Bestand erst danach.</strong>' : ''}</p>
    <details${confirmed ? '' : ' open'}><summary>Neue Fassung schreiben</summary><form class="application-form" data-assessment><p>Ersetzen Sie jede Stelle „[bitte ergänzen]“.</p>
      <label>Wortlaut <textarea name="content" rows="18" maxlength="40000" required>${escapeHtml(draft)}</textarea></label>
      <button class="primary-button">Fassung speichern</button></form></details></section>`;
}

export function documentCard(item, { can_advise: canAdvise, subjects }) {
  const state = item.confirmed ? 'Bestätigt' : item.resolution?.state === 'open' ? 'In der Abstimmung' : item.advice ? 'Beraten' : 'Wartet auf den Rat';
  const advice = item.advice ? `<p>Rat von ${escapeHtml(item.advice.recorded_by)}: ${escapeHtml(item.advice.text)}</p>`
    : canAdvise ? `<form class="application-form" data-advice="${item.id}"><label>Ihr Rat <textarea name="text" rows="3" maxlength="4000" required></textarea></label><button class="primary-button">Rat speichern</button></form>`
      : '<p>Den Rat gibt die bestellte Person für den Datenschutz.</p>';
  const submit = item.advice && !item.confirmed && item.resolution?.state !== 'open' ? `<button class="filter" data-submit="${item.id}">Der Geschäftsleitung vorlegen</button>` : '';
  return `<article class="application-card"><h3>Fassung ${item.id}: ${escapeHtml(subjects[item.subject])} <span class="badge">${state}</span></h3>
    <p>${escapeHtml(`Gespeichert am ${dayOf(item.recorded_at)} von ${item.recorded_by}. Prüfsumme ${item.sha256.slice(0, 12)}.`)}</p>
    ${item.content ? `<details><summary>Wortlaut</summary><p class="claim-text">${escapeHtml(item.content)}</p></details>` : ''}${advice}${submit}</article>`;
}

export function dataProtectionView(data) {
  return `${registerPanel(data)}${assessmentPanel(data)}
    <section class="detail-panel"><h2>Gespeicherte Fassungen</h2><div class="application-list">${data.documents.map((item) => documentCard(item, data)).join('') || '<p>Noch keine.</p>'}</div>
    <p>Bestätigt wird unter <a href="#/governance">Leitung und Beschlüsse</a>.</p></section>`;
}

/** Pfad und Inhalt zu einer Aktion. */
export function dataProtectionRequest(dataset, values) {
  if (dataset.advice) return [`${BASE}/documents/${Number(dataset.advice)}/advice`, { text: values.get('text').trim() }];
  if (dataset.submit) return [`${BASE}/documents/${Number(dataset.submit)}/submit`, {}];
  if (dataset.save) return [`${BASE}/documents`, { subject: dataset.save }];
  return [`${BASE}/documents`, { subject: 'assessment', content: values.get('content').trim() }];
}

export async function mountDataProtection(root) {
  root.innerHTML = `<div class="page-heading"><h1>Datenschutz-Nachweise</h1><p>Verzeichnis, Löschplan und Folgenabschätzung.</p></div><p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = dataProtectionView(await request(BASE)); };
  const send = async (dataset, values, button) => {
    button.disabled = true;
    try {
      await request(...dataProtectionRequest(dataset, values));
      await load();
      status.textContent = 'Gespeichert.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  };
  content.addEventListener('submit', (event) => { event.preventDefault(); send(event.target.dataset, new FormData(event.target), event.target.querySelector('button')); });
  content.addEventListener('click', (event) => { const button = event.target.closest('button[data-save], button[data-submit]'); if (button) send(button.dataset, null, button); });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
