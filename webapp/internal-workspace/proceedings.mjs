/** Verfahren vor Schlichtung, Aufsicht und Gericht in der Akte eines Einspruchs, Schadens oder einer Forderungssache: Verlauf, Fristen, Ergebnis, Umsetzung und Kosten. */
import { escapeHtml } from '../shared/claims.mjs';
import { today } from '../shared/dates.mjs';
import { momentOf } from '../shared/mailbox.mjs';
import { letterBody, letterMessages, letterSection } from './letters.mjs';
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
  ` <span class="badge">${escapeHtml(`${entry.label} ${entry.due_on}: ${entry.overdue ? 'versäumt' : entry.state === 'unread' ? 'nicht geprüft' : entry.state === 'unconfirmed' ? 'nicht bestätigt' : 'läuft ab'}`)}</span>`).join('');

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
    result: () => `Ergebnis vom ${entry.occurred_on}: ${entry.outcome_label}${entry.amount ? `, ${money(entry.amount)}` : ''}`, effect: () => `${labels.bases[entry.basis]} seit ${entry.occurred_on}`,
    implementation: () => entry.remedy ? 'Umgesetzt' : 'Umgesetzt, ohne Änderung in der App', appeal: () => 'Nächste Instanz',
  }[entry.kind]();
}

const money = (amount) => `${amount} EUR`;
const isOwn = (item) => ['payment_order', 'recovery'].includes(item.kind);
const checked = '<label class="check"><input type="checkbox" required> Geprüft. Das Schreiben geht sofort an den Kunden.</label>';
const insured = (part) => part.outcome === 'insured';
const partLabel = (part) => `Nr. ${part.position}, ${part.damage_label}`;

/** Das Ergebnis einer Klage gegen den Kunden wird je Teilschaden zur Entscheidung. */
function defenceFields(item, claim) {
  const parts = claim.items.filter((part) => item.positions.includes(part.position) && insured(part));
  return `<p class="scope-note">${escapeHtml(item.amount ? `Festgestellt sind insgesamt ${money(item.amount)}. Die Leistungen ergeben zusammen diesen Betrag oder schöpfen die Leistungsgrenze aus.` : 'Das Ergebnis sieht keine Zahlung vor. Die Leistung beträgt je Teilschaden 0.')}
    Die Zahlung schlagen Sie danach unter „Zahlungen“ vor, eine zweite Person gibt sie frei.</p>
    ${parts.map((part) => line(escapeHtml(`Leistung insgesamt in EUR, ${partLabel(part)}`), `amounts.${Number(part.position)}`,
    `inputmode="decimal" required value="${parts.length === 1 ? escapeHtml(item.amount ?? '0') : ''}"`)).join('') || '<p>Für keinen betroffenen Teilschaden besteht noch Versicherungsschutz. Eine Leistung ist nicht möglich.</p>'}`;
}

/** Nach einem eigenen Verfahren wird der nicht zugesprochene Teil erlassen, bei mehreren Forderungen je Forderung. */
function recoveryFields(item) {
  const filed = Object.entries(item.filed);
  return `<p class="scope-note">${escapeHtml(item.amount ? `Dem Versicherer stehen ${money(item.amount)} zu.` : 'Dem Versicherer steht nichts zu.')} Auf den übrigen, noch offenen Teil verzichtet er mit der Umsetzung.</p>
    ${item.amount ? filed.map(([position, amount]) => line(escapeHtml(`Zugesprochen in EUR, Forderung ${position} über ${money(amount)}`), `amounts.${Number(position)}`,
    `inputmode="decimal" required value="${filed.length === 1 ? escapeHtml(item.amount) : ''}"`)).join('') : ''}`;
}

function nextSteps(item, dispute) {
  const labels = dispute.proceeding_labels, path = `proceedings/${item.id}`, parts = [], defence = item.kind === 'defence', own = isOwn(item);
  if (item.can_implement && (defence || own)) {
    parts.push(`<h4>Umsetzen</h4>${form('implementation', `${path}/implementation`, `${own ? recoveryFields(item) : defenceFields(item, dispute)}${dispute.recourse_id ? area('Erläuterung für die Akte', 'content', 3) : area('Erläuterung für den Kunden', 'content', 3) + checked}`, dispute.recourse_id ? 'Umsetzen' : 'Umsetzen und informieren', true)}`);
  } else if (item.can_implement) {
    const optional = item.outcome === 'objection' || dispute.decision_kind === 'complaint' || !dispute.proceeding_remedies.length;
    const remedies = dispute.proceeding_remedies.length ? [...dispute.proceeding_remedies, { kind: 'none', label: 'Keine Abhilfe passt, siehe Erläuterung', values: {} }] : [];
    parts.push(`<h4>Umsetzen</h4>${form('implementation', `${path}/implementation`, `${remedyFields(remedies, optional)}
      ${dispute.proceeding_remedies.length ? '' : '<p class="scope-note">Zurzeit ist keine Abhilfe ausführbar. Berichtigen Sie den Vorgang zuerst über die passende Funktion und nennen Sie das in der Erläuterung.</p>'}
      ${area('Erläuterung für den Kunden', 'content', 3)}${checked}`, 'Umsetzen und informieren', true)}`);
  }
  if (Object.keys(item.bases).length) {
    parts.push(`<h4>Wirksamkeit</h4>${form('effect', `${path}/effect`, select('Grund', 'basis', item.bases) + day('Wirksam seit', 'occurred_on') + area('Nachweis', 'content'), 'Wirksamkeit speichern', true)}`);
  }
  if (Object.keys(item.results).length) {
    parts.push(fold(item.outcome ? 'Anderes Ergebnis eintragen' : 'Ergebnis eintragen', form('result', `${path}/result`, select('Ergebnis', 'outcome', item.results) + day('Vom', 'decided_on') +
      (defence ? line('Festgestellter Betrag insgesamt in EUR', 'amount', 'inputmode="decimal"') : '') + (own && item.needs_amount.length ? line('Zugesprochener Betrag in EUR', 'amount', 'inputmode="decimal"') : '') + area('Inhalt', 'content', 3), 'Ergebnis speichern', true) + '<p class="scope-note">Einen Vergleich erst eintragen, wenn ihn niemand mehr widerrufen kann.' +
      `${defence ? ' Der Betrag enthält Zinsen und bereits Gezahltes, aber keine Verfahrenskosten. Er ist nötig, wenn der Anspruch ganz oder teilweise besteht.' : ''}${own && item.needs_amount.length ? ' Der Betrag ist nur bei einem Teilerfolg oder Vergleich nötig, ohne Zinsen und Kosten.' : ''}</p>`));
  }
  if (item.can_appeal) {
    const contested = item.kind === 'payment_order';
    parts.push(fold(contested ? 'Der Kunde verlangt ein Gerichtsverfahren' : 'Rechtsmittel eintragen', form('appeal', `${path}/appeal`, select('Eingelegt von', 'party', item.parties) + line('Gericht', 'body') +
      line('Aktenzeichen, falls bekannt', 'reference', '') + day('Eingelegt am', 'received_on') + area('Gegenstand', 'subject'), contested ? 'Klageverfahren eröffnen' : 'Nächste Instanz eröffnen')));
  }
  return parts.join('');
}

export function proceedingView(item, dispute) {
  const labels = dispute.proceeding_labels, path = `proceedings/${item.id}`, ended = item.state === 'ended', reserve = item.reserves.at(-1);
  const facts = [item.claimant && `Kläger: ${item.claimant}`, item.claimed_amount && `Forderung ${money(item.claimed_amount)}`, item.positions && `Teilschäden Nr. ${item.positions.join(', ')}`,
    item.reference && `Aktenzeichen ${item.reference}`, item.venue && item.venue !== item.body && `Gericht am Wohnsitz: ${item.venue}`, `${isOwn(item) ? 'eingereicht' : 'eingegangen'} ${item.received_on}`, item.state_label, item.outcome_label && `Ergebnis: ${item.outcome_label}${item.amount ? `, ${money(item.amount)}` : ''}`,
    item.basis_label, !ended && (item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig, nötig ist ein Konto mit der Rolle „legal“')];
  return `<article class="application-card"><h3>${escapeHtml(`${item.number}, ${item.kind_label}, ${item.body}`)}</h3><p>${escapeHtml(facts.filter(Boolean).join(' · '))}</p>
    <p class="claim-text">${escapeHtml(item.subject)}</p>
    ${item.reversal ? '<p><strong>Eine frühere Instanz ist schon umgesetzt und wurde anders entschieden. Bitte den Ausgleich prüfen.</strong></p>' : ''}
    ${letterSection(item, dispute.id)}
    <h4>Fristen</h4>${item.deadlines.length ? `<ul>${item.deadlines.map(deadlineItem).join('')}</ul>` : '<p>Keine Frist eingetragen.</p>'}
    ${ended ? '' : fold('Frist ohne Schreiben eintragen', form('deadline', `${path}/deadlines`, line('Bezeichnung', 'label') + day('Letzter Tag laut Schreiben', 'due_on', true) + area('Quelle, etwa Verfügung vom', 'source'), 'Frist speichern', true) +
      '<p class="scope-note">Hier berechnet die App nichts. Eine zweite Person gibt das Datum danach selbst ein.</p>')}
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

/** Klagen der geschädigten Person gegen den Kunden in der Schadenakte. */
export function defenceSection(claim) {
  const parts = claim.items.filter(insured), claimants = [...new Set(parts.map((part) => part.claimant).filter(Boolean))];
  return `<h3>Klagen gegen den Kunden</h3><p class="scope-note">Der Versicherer führt das Verfahren für den Kunden und trägt die Kosten der Verteidigung. Zuständig ist niemand, der zu diesem Schaden einen Streit mit dem Kunden führt.</p>
    ${claim.proceedings.map((item) => proceedingView(item, claim)).join('') || '<p>Keine Klage gespeichert.</p>'}
    ${parts.length ? fold('Klage oder Mahnbescheid aufnehmen', form('defence', `claims/${claim.id}/proceedings`, line('Gericht', 'body') + line('Aktenzeichen, falls bekannt', 'reference', '') +
    day('Beim Kunden zugestellt am', 'received_on') + line('Geschädigte Person', 'claimant', `required value="${escapeHtml(claimants.length === 1 ? claimants[0] : '')}"`) +
    line('Forderung in EUR, falls bekannt', 'claimed_amount', 'inputmode="decimal"') +
    `<fieldset><legend>Betroffene Teilschäden</legend>${parts.map((part) => `<label class="check"><input type="checkbox" name="positions.${Number(part.position)}"${parts.length === 1 ? ' checked' : ''}> ${escapeHtml(partLabel(part))}</label>`).join('')}</fieldset>` +
    area('Gegenstand', 'subject', 3) + checked, 'Verteidigung übernehmen', true))
    : '<p>Eine Abwehr ist nur für Teilschäden mit Versicherungsschutz möglich. Gegen die Deckungsentscheidung kann der Kunde Einspruch einlegen.</p>'}`;
}

/** Laufende Abwehren und offene Freistellungen über der Liste der Schäden. */
export function defenceRows(defences) {
  return defences.length ? `<h3>Klagen gegen Kunden</h3>${defences.map((item) => `<p>${escapeHtml([`${item.claim_number}, ${item.number}`, item.kind_label, item.body, item.state_label,
    item.assignee ? `zuständig: ${item.assignee}` : 'niemand zuständig'].join(' · '))}${deadlineBadges(item)}
    <button type="button" class="filter" data-open="${escapeHtml(item.claim_id)}">Schaden öffnen</button></p>`).join('')}` : '';
}

const amountOf = (text) => text.trim().replace(',', '.');

/** Felder ``name.schlüssel`` werden zu Paaren aus Schlüssel und Wert. */
export function grouped(fields, name) {
  const found = Object.entries(fields).filter(([key]) => key.startsWith(`${name}.`));
  for (const [key] of found) delete fields[key];
  return found.map(([key, value]) => [key.slice(name.length + 1), value]);
}

/** Leere Angaben ohne Pflicht entfallen. */
export function proceedingBody(action, fields) {
  const letter = letterBody(action, fields);
  if (letter) return letter;
  if (action === 'implementation') {
    const amounts = grouped(fields, 'amounts').map(([key, value]) => [key, amountOf(value)]);
    return amounts.length ? { ...fields, amounts: Object.fromEntries(amounts) } : remedyBody(fields);
  }
  if (action === 'defence') fields.positions = grouped(fields, 'positions').map(([key]) => Number(key));
  for (const name of ['reference', 'claimed_amount', ...(action === 'result' ? ['amount'] : [])]) {
    if (name in fields && !fields[name].trim()) delete fields[name];
    else if (name in fields && name !== 'reference') fields[name] = amountOf(fields[name]);
  }
  return fields;
}

export const proceedingMessages = {
  ...letterMessages,
  proceeding: 'Verfahren gespeichert.', defence: 'Klage gespeichert. Der Kunde erhält ein Schreiben.', deadline: 'Frist gespeichert. Sie gilt erst nach der Bestätigung durch eine zweite Person.', confirmation: 'Frist bestätigt.', completion: 'Frist erledigt.',
  cancellation: 'Frist aufgehoben.', note: 'Eintrag gespeichert.', result: 'Ergebnis gespeichert.', effect: 'Wirksamkeit gespeichert.', implementation: 'Umgesetzt. Das Schreiben ist erstellt.',
  appeal: 'Die nächste Instanz ist eröffnet.', cost: 'Kosten gespeichert.', 'proceeding-assignment': 'Zuständigkeit gespeichert.',
};
