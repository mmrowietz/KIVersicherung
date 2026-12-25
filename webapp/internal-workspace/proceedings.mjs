/** Verfahren vor Schlichtung, Aufsicht und Gericht in der Einspruchsakte: Verlauf, Fristen, Ergebnis, Umsetzung und Kosten. */
import { escapeHtml } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { momentOf } from '../shared/mailbox.mjs';
import { choices, choose, remedyBody, remedyFields } from './dispute-review.mjs';

const area = (label, name, rows = 2) => `<label>${label} <textarea name="${name}" rows="${rows}" maxlength="4000" required></textarea></label>`;
const line = (label, name, attributes = 'required') => `<label>${label} <input name="${name}" maxlength="200" ${attributes}></label>`;
const day = (label, name, future = false) => `<label>${label} <input name="${name}" type="date" ${future ? '' : `value="${today()}" max="${today()}"`} required></label>`;
const select = (label, name, labels, first = choose) => `<label>${label} <select name="${name}" required>${first}${choices(labels)}</select></label>`;
const form = (action, path, body, button, primary = false) =>
  `<form class="application-form" data-claim="${action}" data-path="${escapeHtml(path)}"${action === 'implementation' ? ' data-remedies' : ''}>${body}<button class="${primary ? 'primary-button' : 'filter'}">${button}</button></form>`;
const fold = (title, body) => `<details><summary>${escapeHtml(title)}</summary>${body}</details>`;

/** Kurze Warnung zu einer Frist, überall wo der Fall erscheint. */
export const deadlineBadges = (item) => (item.deadline_alerts ?? []).map((entry) =>
  ` <span class="badge">${escapeHtml(`${entry.label} ${entry.due_on}: ${entry.overdue ? 'versäumt' : entry.state === 'unconfirmed' ? 'nicht bestätigt' : 'läuft ab'}`)}</span>`).join('');

const STEPS = {
  confirmation: () => 'bestätigt', reminder: (step) => step.days ? `Erinnerung, noch höchstens ${step.days} Tage` : 'Erinnerung am letzten Tag', missed: () => 'als versäumt gespeichert',
  completion: (step) => `erledigt am ${step.occurred_on}: ${step.content}`, cancellation: (step) => `aufgehoben: ${step.content}`,
};

export function deadlineItem(entry) {
  const path = `proceeding-deadlines/${entry.id}`, open = ['unconfirmed', 'confirmed'].includes(entry.state);
  return `<li><strong>${escapeHtml(`${entry.due_on}, ${entry.label}`)}</strong>: ${escapeHtml(entry.overdue && open ? 'Tag verstrichen, ohne Nachweis' : entry.state_label)}${entry.late && entry.state !== 'missed' ? ', war versäumt' : ''}
    <br>${escapeHtml(`Quelle: ${entry.source}, eingetragen von ${entry.recorded_by}`)}
    ${entry.entries.map((step) => `<br>${escapeHtml(`${momentOf(step.recorded_at)}, ${step.recorded_by}: ${STEPS[step.kind](step)}`)}`).join('')}
    ${entry.state === 'unconfirmed' ? form('confirmation', `${path}/confirmation`, day('Datum aus dem Schreiben, von einer zweiten Person', 'due_on', true), 'Frist bestätigen', true) : ''}
    ${['confirmed', 'missed'].includes(entry.state) ? fold('Als erledigt eintragen', form('completion', `${path}/completion`, area('Nachweis', 'content') + day('Erledigt am', 'completed_on'), 'Erledigt speichern', true)) : ''}
    ${open ? fold('Aufheben', form('cancellation', `${path}/cancellation`, area('Grund', 'content'), 'Frist aufheben')) : ''}</li>`;
}

function entryText(entry, labels) {
  return {
    note: () => `${labels.notes[entry.topic]}, ${entry.occurred_on}`, assignment: () => `Zuständig: ${entry.assignee}`,
    result: () => `Ergebnis vom ${entry.occurred_on}: ${labels.outcomes[entry.outcome]}`, effect: () => `${labels.bases[entry.basis]} seit ${entry.occurred_on}`,
    implementation: () => entry.remedy ? 'Umgesetzt' : 'Umgesetzt, ohne Abhilfe in der App', appeal: () => 'Nächste Instanz',
  }[entry.kind]();
}

const money = (amount) => `${amount} EUR`;

function nextSteps(item, dispute) {
  const labels = dispute.proceeding_labels, path = `proceedings/${item.id}`, parts = [];
  if (item.can_implement) {
    const optional = item.outcome === 'objection' || dispute.decision_kind === 'complaint' || !dispute.proceeding_remedies.length;
    const remedies = dispute.proceeding_remedies.length ? [...dispute.proceeding_remedies, { kind: 'none', label: 'Keine Abhilfe passt, siehe Erläuterung', values: {} }] : [];
    parts.push(`<h4>Umsetzen</h4>${form('implementation', `${path}/implementation`, `${remedyFields(remedies, optional)}
      ${dispute.proceeding_remedies.length ? '' : '<p class="scope-note">Zurzeit ist keine Abhilfe ausführbar. Berichtigen Sie den Vorgang zuerst über die passende Funktion und nennen Sie das in der Erläuterung.</p>'}
      ${area('Erläuterung für den Kunden', 'content', 3)}<label class="check"><input type="checkbox" required> Geprüft. Das Schreiben geht sofort an den Kunden.</label>`, 'Umsetzen und informieren', true)}`);
  }
  if (Object.keys(item.bases).length) {
    parts.push(`<h4>Wirksamkeit</h4>${form('effect', `${path}/effect`, select('Grund', 'basis', item.bases) + day('Wirksam seit', 'occurred_on') + area('Nachweis', 'content'), 'Wirksamkeit speichern', true)}`);
  }
  if (Object.keys(item.results).length) {
    parts.push(fold(item.outcome ? 'Anderes Ergebnis eintragen' : 'Ergebnis eintragen', form('result', `${path}/result`, select('Ergebnis', 'outcome', item.results) + day('Vom', 'decided_on') +
      area('Inhalt', 'content', 3), 'Ergebnis speichern', true) + '<p class="scope-note">Einen Vergleich erst eintragen, wenn ihn niemand mehr widerrufen kann.</p>'));
  }
  if (item.can_appeal) {
    parts.push(fold('Rechtsmittel eintragen', form('appeal', `${path}/appeal`, select('Eingelegt von', 'party', labels.parties) + line('Gericht', 'body') +
      line('Aktenzeichen, falls bekannt', 'reference', '') + day('Eingelegt am', 'received_on') + area('Gegenstand', 'subject'), 'Nächste Instanz eröffnen')));
  }
  return parts.join('');
}

export function proceedingView(item, dispute) {
  const labels = dispute.proceeding_labels, path = `proceedings/${item.id}`, ended = item.state === 'ended', reserve = item.reserves.at(-1);
  const facts = [item.reference && `Aktenzeichen ${item.reference}`, `eingegangen ${item.received_on}`, item.state_label, item.outcome_label && `Ergebnis: ${item.outcome_label}`,
    item.basis_label, !ended && (item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig, nötig ist ein Konto mit der Rolle „legal“')];
  return `<article class="application-card"><h3>${escapeHtml(`${item.number}, ${item.kind_label}, ${item.body}`)}</h3><p>${escapeHtml(facts.filter(Boolean).join(' · '))}</p>
    <p class="claim-text">${escapeHtml(item.subject)}</p>
    ${item.reversal ? '<p><strong>Eine frühere Instanz ist schon umgesetzt und wurde anders entschieden. Bitte den Ausgleich prüfen.</strong></p>' : ''}
    <h4>Fristen</h4>${item.deadlines.length ? `<ul>${item.deadlines.map(deadlineItem).join('')}</ul>` : '<p>Keine Frist eingetragen.</p>'}
    ${ended ? '' : fold('Frist eintragen', form('deadline', `${path}/deadlines`, line('Bezeichnung', 'label') + day('Letzter Tag laut Schreiben', 'due_on', true) + area('Quelle, etwa Verfügung vom', 'source'), 'Frist speichern', true) +
      '<p class="scope-note">Die App berechnet keine Frist. Eine zweite Person gibt das Datum danach selbst ein.</p>')}
    ${nextSteps(item, dispute)}
    <h4>Verlauf</h4><ol class="mailbox-entries">${item.entries.map((entry) => `<li class="internal"><strong>${escapeHtml(entryText(entry, labels))}</strong>, ${
    escapeHtml(`${momentOf(entry.recorded_at)}, erfasst von ${entry.recorded_by}`)}${entry.content ? `<br><span class="claim-text">${escapeHtml(entry.content)}</span>` : ''}</li>`).join('')}</ol>
    ${ended ? '' : fold('Eintrag hinzufügen', form('note', `${path}/notes`, select('Art', 'topic', labels.notes) + day('Tag', 'occurred_on', true) + area('Text oder Aktenzeichen', 'content'), 'Eintrag speichern'))}
    ${ended || !dispute.proceeding_staff.length ? '' : fold('Zuständigkeit ändern', form('proceeding-assignment', `${path}/assignment`,
    select('Zuständige Person', 'assignee', Object.fromEntries(dispute.proceeding_staff.map((name) => [name, name]))), 'Zuweisen'))}
    <h4>Kosten</h4><p>${escapeHtml(`Erfasst ${money(item.cost_total)} · Reserve ${money(reserve.amount)} (${reserve.basis_label})`)}</p>
    ${item.costs.length ? `<ul>${item.costs.map((cost) => `<li>${escapeHtml(`${cost.incurred_on}, ${cost.kind_label}: ${cost.kind === 'reimbursement' ? '−' : ''}${money(cost.amount)}, ${cost.description}`)}</li>`).join('')}</ul>` : ''}
    ${fold('Kosten erfassen', form('cost', `${path}/costs`, select('Art', 'kind', labels.costs) + line('Betrag in EUR', 'amount', 'inputmode="decimal" required') + day('Vom', 'incurred_on') + area('Beleg', 'description'), 'Kosten speichern') +
      '<p class="scope-note">Gezahlt oder gebucht wird dabei nichts.</p>')}</article>`;
}

export function proceedingSection(dispute) {
  return `<h3>Verfahren außerhalb des Hauses</h3><p class="scope-note">Ergebnis, Wirksamkeit und Umsetzung trägt nur die zuständige Person ein. Solange ein Verfahren läuft, bleibt der Schutz des Kunden bestehen.</p>
    ${dispute.proceedings.map((item) => proceedingView(item, dispute)).join('') || '<p>Kein Verfahren vorhanden.</p>'}
    ${fold('Verfahren aufnehmen', form('proceeding', `disputes/${dispute.id}/proceedings`, select('Art', 'kind', dispute.proceeding_labels.kinds) + line('Stelle, etwa Amtsgericht', 'body') +
    line('Aktenzeichen, falls bekannt', 'reference', '') + day('Eingegangen oder zugestellt am', 'received_on') + area('Gegenstand', 'subject', 3), 'Verfahren speichern', true))}`;
}

/** Leere Angaben ohne Pflicht entfallen. */
export function proceedingBody(action, fields) {
  if (action === 'implementation') return remedyBody(fields);
  if ('reference' in fields && !fields.reference.trim()) delete fields.reference;
  return fields;
}

export const proceedingMessages = {
  proceeding: 'Verfahren gespeichert.', deadline: 'Frist gespeichert. Sie gilt erst nach der Bestätigung durch eine zweite Person.', confirmation: 'Frist bestätigt.', completion: 'Frist erledigt.',
  cancellation: 'Frist aufgehoben.', note: 'Eintrag gespeichert.', result: 'Ergebnis gespeichert.', effect: 'Wirksamkeit gespeichert.', implementation: 'Umgesetzt. Das Schreiben ist erstellt.',
  appeal: 'Die nächste Instanz ist eröffnet.', cost: 'Kosten gespeichert.', 'proceeding-assignment': 'Zuständigkeit gespeichert.',
};
