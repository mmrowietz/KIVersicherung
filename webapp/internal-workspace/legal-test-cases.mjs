/** Erzeugte Testfälle: Die Rolle legal beurteilt Abweichungen und Stichproben, je zwei Personen. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { adoptionSection, testCasePage } from '../shared/cross-tests.mjs';

const API = '/api/internal/legal/test-cases', RUNS = '/api/internal/legal/test-runs';

export const testCaseOverview = () => '<section class="detail-panel"><h2>Testfälle für Modelle</h2><p>Stimmen die Wahrheitswerte, die Modelle erfunden haben, und welche Läufe gehören zum Fallbestand?</p><p><a href="#/legal/testfaelle">Fälle beurteilen</a></p></section>';

function show(root, data, message = '') {
  root.innerHTML = `<a class="back-link" href="#/legal">← Rechtsdatenbank</a><div class="page-heading"><h1>Testfälle</h1></div><p role="status" aria-live="polite" data-message></p>${testCasePage(data)}${adoptionSection(data)}`;
  const status = root.querySelector('[data-message]');
  status.textContent = message;
  const send = (form, path, values, done) => form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try { show(root, await request(path, values(Object.fromEntries(new FormData(form)))), done); } catch (error) { status.textContent = error.message; button.disabled = false; }
    root.querySelector('[data-message]')?.scrollIntoView({ block: 'nearest' });
  });
  root.querySelectorAll('[data-case]').forEach((card) => send(card.querySelector('form'), `${API}/${card.dataset.case}`, (values) => values, 'Urteil gespeichert.'));
  root.querySelectorAll('[data-adoption]').forEach((form) => {
    const adopt = form.dataset.adopt === 'true';
    send(form, `${RUNS}/${form.dataset.adoption}/adoption`, ({ reason }) => ({ adopt, reason }), `${adopt ? 'Fälle übernommen' : 'Fälle zurückgezogen'}. Die Modelle der Aufgabe sind neu zu messen und freizugeben.`);
  });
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
