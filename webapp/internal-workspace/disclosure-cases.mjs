/** Falsche Angaben und Gefahrerhöhung: Fall anlegen, Antwort erfassen, Verschulden bewerten, Schreiben unterschreiben. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';
import { answerFields, factsText } from '../shared/disclosure.mjs';

const BASE = '/api/internal/disclosure-cases';
const options = (items, chosen) => Object.entries(items).map(([code, label]) => `<option value="${escapeHtml(code)}"${code === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('');

export function caseCard(item) {
  const until = item.state === 'closed' ? `Ergebnis: ${item.outcome_label}.`
    : item.state === 'hearing' ? `Der Kunde kann bis ${item.hearing.answer_until} Stellung nehmen. Letzter Tag für ein Schreiben: ${item.act_until}.`
      : `Das Schreiben muss spätestens am ${item.act_until} hinaus.`;
  return `<article class="application-card"><h3><a href="#/disclosure-cases/${Number(item.id)}">${escapeHtml(`${item.kind_label}, Police ${item.policy_id}`)}</a> <span class="badge">${escapeHtml(item.state_label)}</span></h3>
    <p>${escapeHtml(`${factsText(item.stated)} statt ${factsText(item.actual)}. Bekannt seit ${item.known_on}.`)}</p><p>${escapeHtml(until)}</p></article>`;
}

export function openForm(data) {
  return `<form class="application-form" data-open>
    <label>Vertragsnummer <input name="policy_id" maxlength="40" required></label>
    <label>Art <select name="kind">${options(data.kinds)}</select></label>
    <label data-increase>Ursache der Erhöhung <select name="cause"><option value="">Keine Gefahrerhöhung</option>${options(data.causes)}</select></label>
    <label data-increase>Gefahr erhöht seit <input name="occurred_on" type="date"></label>
    <label>Uns bekannt seit <input name="known_on" type="date" required></label>
    <p class="scope-note">Ab diesem Tag läuft die Frist von einem Monat. Es zählt der Tag, an dem das Unternehmen davon erfuhr, nicht der Tag der Eingabe.</p>
    <fieldset><legend>Richtige Angabe</legend><p class="scope-note">Entweder das Geburtsdatum oder Familienstand und Kinderzahl. Die bisherige Angabe liest die App aus dem Vertrag.</p>
      <label>Geburtsdatum <input name="birth_date" type="date"></label>
      <label>Familienstand <select name="family"><option value="">Unverändert</option><option value="Single">Single</option><option value="Couple">Paar</option></select></label>
      <label>Kinderzahl <input name="children" type="number" min="0" max="10"></label></fieldset>
    <label>Woher wissen wir das? <textarea name="evidence" rows="3" maxlength="${Number(data.max_text)}" required></textarea></label>
    <p class="scope-note">Der Kunde liest diesen Text im Schreiben. Nennen Sie keine anderen Personen.</p>
    <label>Hinweis auf Arglist, nur intern <textarea name="deception" rows="2" maxlength="${Number(data.max_text)}"></textarea></label>
    <button class="primary-button">Fall anlegen und Kunden anhören</button></form>`;
}

/** Folgen zu einer Bewertung. Die erste, die den Vertrag erhält, ist die mildeste nach „Keine Folgen“. */
export function measureOptions(item, fault) {
  return (item.options.find((entry) => entry.fault === fault)?.measures ?? []).map(({ measure, label, basis, act_until: until, written }) =>
    ({ value: measure, label: `${label}${basis ? ` (${basis})` : ''}${until ? `, bis ${until}` : ''}${written ? ', mit Unterschrift' : ''}` }));
}

const selectOf = (name, items) => `<select name="${name}">${items.map((entry) => `<option value="${escapeHtml(entry.value)}">${escapeHtml(entry.label)}</option>`).join('')}</select>`;

export function caseView(item, data) {
  const { finding } = item, decision = item.decisions.at(-1);
  const rows = [['Vertrag', `Police ${item.policy_id}, ${item.customer_name}`], ['Bisher im Vertrag', factsText(item.stated)], ['Richtige Angabe', factsText(item.actual)],
    ['Gilt seit', item.occurred_on], ['Uns bekannt seit', item.known_on], ...(item.cause ? [['Ursache', data.causes[item.cause]]] : []), ['Quelle', item.evidence], ...(item.deception ? [['Hinweis auf Arglist, nur intern', item.deception]] : []),
    ['Jahresbeitrag damals', `${finding.premium_before} ${finding.currency}`],
    ['Mit richtiger Angabe', finding.insurable ? `${finding.premium_after} ${finding.currency}${finding.increase === null ? '' : ` (${finding.increase} %)`}` : `Nicht angenommen: ${finding.acceptance_reason}`],
    ...(item.kind === 'false_statement' ? [['Hinweis nach § 19 Abs. 5 VVG vor dem Antrag', finding.notified ? 'Ja' : 'Nein. Nur eine Anfechtung wegen Arglist ist möglich.']] : []),
    ...(item.last_day ? [['Letzter Tag für ein Schreiben', item.act_until]] : [])];
  const answers = item.answers.map((answer) => `<li class="claim-text">${escapeHtml(`${answer.effective_at}, ${answer.channel === 'customer' ? 'im Portal' : 'erfasst von ' + answer.recorded_by}: ${data.positions[answer.position]}${answer.content ? '. ' + answer.content : ''}`)}</li>`).join('');
  const faults = item.options.map(({ fault, label }) => ({ value: fault, label }));
  return `<section class="detail-panel"><h2>${escapeHtml(item.kind_label)} <span class="badge">${escapeHtml(item.state_label)}</span></h2>
      <dl>${rows.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd class="claim-text">${escapeHtml(value)}</dd>`).join('')}</dl></section>
    ${item.result ? `<section class="detail-panel"><h2>Ergebnis</h2><p>${escapeHtml(`${item.outcome_label} am ${dayOf(item.result.recorded_at)}.${Object.values(data.measures).includes(item.result.reason) ? '' : ' ' + item.result.reason}`)}</p>
      ${item.result.contract_day ? `<p>${escapeHtml(`Wirksam ab ${item.result.contract_day}.`)}</p>` : ''}</section>` : ''}
    ${item.hearing ? `<section class="detail-panel"><h2>Anhörung</h2><p>${escapeHtml(`Frist für die Antwort: ${item.hearing.answer_until}.`)}</p>${answers ? `<ul>${answers}</ul>` : '<p>Noch keine Antwort.</p>'}
      ${item.result ? '' : `<details><summary>Antwort aus einem Brief oder Anruf erfassen</summary><form class="application-form" data-disclosure-answer="${Number(item.id)}">${answerFields(data)}</form></details>`}</section>` : ''}
    ${item.decisions.length ? `<section class="detail-panel"><h2>Entscheidungen</h2><ul>${item.decisions.map((entry) => `<li class="claim-text">${escapeHtml(`${dayOf(entry.recorded_at)}, ${entry.recorded_by}: ${data.faults[entry.fault]}, ${data.measures[entry.measure]}. ${entry.reason}`)}</li>`).join('')}</ul></section>` : ''}
    ${item.letter ? `<section class="detail-panel"><h2>Schreiben unterschreiben</h2><p>Die Entscheidung wirkt erst, wenn dieses Schreiben von Hand unterschrieben und abgesandt ist (§ 21 Abs. 1 VVG). Letzter Tag: ${escapeHtml(decision.act_until)}.</p>
      <h3>${escapeHtml(item.letter.title)}</h3><pre class="application-result">${escapeHtml(item.letter.lines.join('\n'))}</pre>
      <form class="application-form" data-sign="${Number(item.id)}" data-sha256="${escapeHtml(item.letter.sha256)}"><label><input type="checkbox" required> Das Schreiben ist von Hand unterschrieben und abgesandt</label>
        <button class="primary-button">Bestätigen und ausführen</button></form></section>` : ''}
    ${item.letter_problem ? `<section class="detail-panel"><p role="alert">${escapeHtml(item.letter_problem)}</p></section>` : ''}
    ${item.options.length ? `<section class="detail-panel"><h2>${decision ? 'Anders entscheiden' : 'Entscheiden'}</h2>
      <p>Bewerten Sie, ob der Kunde etwas dafür kann. Danach stehen nur die Folgen zur Wahl, die das Gesetz dafür zulässt. Ist die Lage inzwischen wieder wie im Vertrag, wählen Sie „Keine Folgen“.</p>
      <form class="application-form" data-decide="${Number(item.id)}"><label>Verschulden ${selectOf('fault', faults)}</label>
        <label>Folge ${selectOf('measure', measureOptions(item, faults[0].value))}</label>
        <label>Begründung <textarea name="reason" rows="4" maxlength="${Number(data.max_text)}" required></textarea></label>
        <p class="scope-note">Der Kunde liest die Begründung im Schreiben, außer bei „Keine Folgen“.</p><button class="primary-button">Entscheidung speichern</button></form></section>` : ''}`;
}

/** Pfad und Inhalt zu einem Formular. */
export function disclosureRequest(dataset, values) {
  const text = (name) => (values.get(name) ?? '').trim();
  if (dataset.disclosureAnswer) return [`${BASE}/${Number(dataset.disclosureAnswer)}/answers`, { position: values.get('position'), content: text('content') }];
  if (dataset.decide) return [`${BASE}/${Number(dataset.decide)}/decision`, { fault: values.get('fault'), measure: values.get('measure'), reason: text('reason') }];
  if (dataset.sign) return [`${BASE}/${Number(dataset.sign)}/signature`, { sha256: dataset.sha256 }];
  const actual = {}, increase = values.get('kind') === 'risk_increase';
  for (const name of ['birth_date', 'family']) if (text(name)) actual[name] = text(name);
  if (text('children') !== '') actual.children = Number(text('children'));
  return [BASE, { policy_id: text('policy_id'), case: { kind: values.get('kind'), cause: increase ? values.get('cause') || null : null, occurred_on: increase ? text('occurred_on') || null : null,
    known_on: text('known_on'), actual, evidence: text('evidence'), deception: text('deception') || null } }];
}

export async function mountDisclosureCases(root, id) {
  root.innerHTML = `<div class="page-heading"><h1>Falsche Angaben und Gefahrerhöhung</h1><p>${id ? '<a href="#/disclosure-cases">Alle Fälle</a>' : 'Der Kunde wird immer gehört, bevor eine Person entscheidet.'}</p></div>
    <p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  let shown;
  const show = (item, data) => { shown = item; content.innerHTML = caseView(item, data); };
  const load = async () => {
    const data = await request(BASE);
    if (id) { show((await request(`${BASE}/${Number(id)}`)).case, data); return; }
    content.innerHTML = `<section class="detail-panel"><h2>Fälle</h2><div class="application-list">${data.cases.map(caseCard).join('') || '<p>Noch keine.</p>'}</div></section>
      <section class="detail-panel"><h2>Neuer Fall</h2>${openForm(data)}</section>`;
    markIncrease();
  };
  const markIncrease = () => {
    const form = content.querySelector('[data-open]'), increase = form.elements.kind.value === 'risk_increase';
    form.querySelectorAll('[data-increase]').forEach((label) => { label.hidden = !increase; });
    form.elements.cause.required = form.elements.occurred_on.required = increase;
    form.elements.birth_date.closest('label').hidden = increase;
    form.elements.deception.closest('label').hidden = increase;
    if (increase) form.elements.birth_date.value = form.elements.deception.value = '';
  };
  content.addEventListener('change', (event) => {
    if (event.target.name === 'kind') markIncrease();
    if (event.target.name === 'fault') event.target.form.elements.measure.innerHTML = measureOptions(shown, event.target.value).map((entry) => `<option value="${escapeHtml(entry.value)}">${escapeHtml(entry.label)}</option>`).join('');
  });
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button');
    button.disabled = true;
    try {
      const { case: item } = await request(...disclosureRequest(event.target.dataset, new FormData(event.target)));
      if (!id) { location.hash = `#/disclosure-cases/${item.id}`; return; }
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
