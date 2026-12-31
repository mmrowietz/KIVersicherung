/** Erzeugte Testfälle: Die Rolle legal beurteilt Abweichungen und Stichproben, je zwei Personen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { testCasePage } from '../shared/cross-tests.mjs';

const API = '/api/internal/legal/test-cases';

export const testCaseOverview = () => '<section class="detail-panel"><h2>Testfälle für Modelle</h2><p>Stimmen die Wahrheitswerte, die Modelle erfunden haben?</p><p><a href="#/legal/testfaelle">Fälle beurteilen</a></p></section>';

function show(root, data, message = '') {
  root.innerHTML = `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Testfälle</h1></div><p role="status" aria-live="polite" data-message></p>${testCasePage(data)}`;
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  root.querySelectorAll('[data-case]').forEach((card) => card.querySelector('form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.target, button = form.querySelector('button'), values = Object.fromEntries(new FormData(form));
    button.disabled = true;
    try { show(root, await request(`${API}/${card.dataset.case}`, values), 'Urteil gespeichert.'); } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  }));
}

export async function mountTestCases(root, setTitle) {
  try {
    const data = await request(API);
    if (!root.isConnected) return;
    show(root, data);
    setTitle('Testfälle');
  } catch (error) {
    if (root.isConnected) root.innerHTML = `<div class="notice">${escapeHtml(error.message)}</div>`;
  }
}
