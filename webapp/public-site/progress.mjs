/** Schrittanzeige einer Strecke. */
import { escapeHtml } from '../shared/claims.mjs';

export function progress(steps, current) {
  return `<ol class="progress" aria-label="Fortschritt">${steps.map((step, index) =>
    `<li${index === current ? ' aria-current="step"' : ''}${index < current ? ' class="done"' : ''}><span class="progress-number" aria-hidden="true">${index < current ? '✓' : index + 1}</span><span class="progress-name">${
      escapeHtml(step)}${index < current ? '<span class="visually-hidden"> (erledigt)</span>' : ''}</span></li>`).join('')}</ol>`;
}
