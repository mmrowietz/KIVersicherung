/** Arbeitskorb: alle Fälle, die eine Person brauchen, nach Frist. Er entscheidet nichts, sondern führt auf die Seite des Falls. */
import { escapeHtml, request } from '../shared/claims.mjs';

const BASE = '/api/internal/worklist';
const CHOSEN = 'worklist-case';
const SOURCE = { law: 'gesetzliche Frist', own: 'eigene Frist' };
const ROLES = { management: 'Rolle management nötig', legal: 'Rolle legal nötig', admin: 'Rolle admin nötig' };

export const dueText = (item) => !item.due_on ? 'Ohne Frist'
  : `${item.overdue ? 'Überfällig seit' : 'Bis'} ${item.due_on} (${SOURCE[item.source]}: ${item.basis})`;

export function caseCard(item) {
  const meta = [item.label, item.assignee && `Zuständig: ${item.assignee}`, ROLES[item.role],
    item.reminded && `Erinnerung an ${item.reminded_to || 'die Geschäftsleitung'}`].filter(Boolean).join(' · ');
  return `<article class="application-card"><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.reason)}</p>
    <p${item.overdue ? ' class="notice"' : ''}>${escapeHtml(dueText(item))}</p><p><small>${escapeHtml(meta)}</small></p>
    <p><a class="filter" data-case href="${escapeHtml(item.href)}">Fall öffnen</a></p></article>`;
}

/** Grund und Frist des gewählten Falls über der Fachseite, solange deren Adresse geöffnet ist. */
export function caseBanner(content, hash, storage = sessionStorage) {
  const chosen = JSON.parse(storage.getItem(CHOSEN) || 'null');
  if (chosen?.href !== hash) return;
  content.insertAdjacentHTML('afterbegin', `<aside class="notice"><strong>Aus dem Arbeitskorb: ${escapeHtml(chosen.title)}</strong><br>${escapeHtml(chosen.reason)} ${
    escapeHtml(dueText(chosen))} <a href="#/worklist">Zurück zum Arbeitskorb</a></aside>`);
}

export function caseList(cases) {
  return cases.length ? cases.map(caseCard).join('') : '<p>Kein Fall wartet auf eine Person.</p>';
}

export function deputyForms(data) {
  return data.kinds.map((kind) => `<form class="application-form" data-kind="${escapeHtml(kind.code)}"><label>${escapeHtml(kind.label)}
    <select name="deputy" required><option value="">Bitte wählen</option>${data.staff.map((name) =>
    `<option${name === data.deputies[kind.code] ? ' selected' : ''}>${escapeHtml(name)}</option>`).join('')}</select></label>
    <button class="filter">Speichern</button></form>`).join('');
}

export function worklistView(data) {
  const present = data.kinds.filter((kind) => kind.count);
  return `<section class="detail-panel"><h2>Offene Fälle (${data.cases.length})</h2>
      ${present.length ? `<p>${escapeHtml(present.map((kind) => `${kind.label}: ${kind.count}`).join(' · '))}</p>` : ''}${caseList(data.cases)}</section>
    ${data.can_assign ? `<section class="detail-panel"><h2>Vertretung</h2><p>Sie wird drei Werktage vor Ablauf einer Frist erinnert.</p>${deputyForms(data)}</section>` : ''}`;
}

export async function mountWorklist(root) {
  root.innerHTML = `<div class="page-heading"><h1>Arbeitskorb</h1><p>Alle Fälle, die eine Person brauchen, die nächste Frist zuerst.</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  let cases = [];
  const load = async () => {
    const data = await request(BASE);
    cases = data.cases;
    content.innerHTML = worklistView(data);
  };
  content.addEventListener('click', (event) => {
    const link = event.target.closest('[data-case]');
    if (!link) return;
    const found = cases.find((item) => item.href === link.getAttribute('href') && item.title === link.closest('article').querySelector('h3').textContent);
    sessionStorage.setItem(CHOSEN, JSON.stringify(found || null));
  });
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button');
    button.disabled = true;
    try {
      await request(`${BASE}/kinds/${encodeURIComponent(event.target.dataset.kind)}/deputy`, Object.fromEntries(new FormData(event.target)));
      await load();
      status.textContent = 'Vertretung gespeichert.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
