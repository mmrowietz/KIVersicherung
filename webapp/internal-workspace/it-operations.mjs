/** IT-Betrieb: Sicherungen, Notfallplan, Dienstleister und Systemverzeichnis. */
import { escapeHtml, request } from '../shared/claims.mjs';
import { dayOf, momentOf, today } from '../shared/dates.mjs';

const BASE = '/api/internal/it-operations';
const TESTS = { passed: 'Bestanden', failed: 'Gescheitert' };
const size = (bytes) => bytes >= 1e6 ? `${(bytes / 1e6).toLocaleString('de-DE', { maximumFractionDigits: 1 })} MB` : `${Math.ceil(bytes / 1e3).toLocaleString('de-DE')} kB`;
const table = (heads, rows) => `<div class="db-scroll"><table><thead><tr>${heads.map((head) => `<th scope="col">${escapeHtml(head)}</th>`).join('')}</tr></thead>
  <tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(String(cell ?? ''))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

export function backupPanel({ backups, place, running, keep_days: days, test_days: interval }) {
  const rows = backups.map((item) => [momentOf(item.recorded_at), size(item.bytes), item.entries.map((entry) => entry.name).join(', '), item.test ? `${TESTS[item.test.outcome]} am ${dayOf(item.test.recorded_at)}` : '']);
  return `<section class="detail-panel"><h2>Sicherungen</h2><p>Jeden Tag entsteht eine Sicherung. Sie bleibt ${days} Tage. Alle ${interval} Tage wird eine zur Probe wiederhergestellt und verglichen.</p>
    <p>Ort: ${escapeHtml(place.label)}.${place.code === 'separate' ? '' : ' <strong>Bei einem Defekt des Datenträgers gehen auch die Sicherungen verloren.</strong> Die Technik stellt mit KIV_BACKUP_DIR einen anderen Datenträger ein.'}</p>
    ${running ? '' : '<p><strong>Der tägliche Lauf arbeitet nicht.</strong> Er ist angehalten oder wartet auf die Freigabe unter <a href="#/oversight">Automatische Abläufe</a>. Die Technik kann mit python3 -m backend.jobs.backups create von Hand sichern.</p>'}
    ${rows.length ? table(['Erstellt', 'Größe', 'Inhalt', 'Probe'], rows) : `<p>Es gibt noch keine Sicherung.${running ? ' Der nächste Tageslauf erstellt sie.' : ''}</p>`}</section>`;
}

export function planPanel({ plan }) {
  const state = !plan.adopted ? 'Es gibt noch keinen beschlossenen Notfallplan.' : `„${plan.adopted.title}“ gilt seit ${dayOf(plan.adopted.decided_at)} und ist bis zum ${dayOf(plan.due_on)} neu zu beschließen.`;
  return `<section class="detail-panel"><h2>Notfallplan</h2><p>${escapeHtml(state)}</p>
    ${plan.adopted ? `<details><summary>Geltender Plan</summary><p class="claim-text">${escapeHtml(plan.adopted.content)}</p></details>` : ''}
    ${plan.waiting ? '<p>Eine neue Fassung wartet auf die Abstimmung unter <a href="#/governance">Leitung und Beschlüsse</a>.</p>'
    : `<details${plan.due ? ' open' : ''}><summary>Neue Fassung vorlegen</summary><form class="application-form" data-plan><p>Der Entwurf stammt aus dem Systemverzeichnis. Ersetzen Sie jede Stelle „${escapeHtml(plan.missing)}“.</p>
      <label>Titel <input name="title" maxlength="160" value="Notfallplan ${today().slice(0, 4)}" required></label>
      <label>Wortlaut <textarea name="content" rows="18" maxlength="4000" required>${escapeHtml(plan.draft)}</textarea></label><button class="primary-button">Zur Abstimmung vorlegen</button></form></details>`}</section>`;
}

const option = (value, label, chosen) => `<option value="${escapeHtml(value)}"${value === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`;

/** Formular für einen bekannten Dienstleister oder, ohne ``item``, für einen neuen. */
export function providerForm(item, { kinds, people, resolutions }) {
  const text = (name) => escapeHtml(item?.[name] ?? '');
  return `<form class="application-form" data-provider="${escapeHtml(item?.code ?? '')}">
    ${item ? '' : '<label>Name <input name="title" maxlength="160" required></label><label>Leistung <input name="service" maxlength="160" required></label>'}
    <label>Art <select name="kind" required><option value="">Bitte wählen</option>${kinds.map((kind) => option(kind.code, `${kind.label} (${kind.basis})`, item?.kind)).join('')}</select></label>
    <label><input type="checkbox" name="important"${item?.important ? ' checked' : ''}> Betrifft eine wichtige oder kritische Aufgabe</label>
    <label>Beauftragte Person <select name="person"><option value="">Keine</option>${people.map((name) => option(name, name, item?.person)).join('')}</select></label>
    <label>Vertrag, etwa Nummer und Datum <input name="contract" maxlength="160" value="${text('contract')}"></label>
    <label>Plan für den Ausstieg <textarea name="exit_plan" rows="2" maxlength="2000">${text('exit_plan')}</textarea></label>
    <label>Beschluss der Leitung <select name="resolution_id"><option value="">Keiner</option>${resolutions.map((entry) => option(entry.id, entry.title, item?.resolution_id)).join('')}</select></label>
    <label>Der Aufsicht angezeigt am <input name="notified_on" type="date" max="${today()}" value="${text('notified_on')}"></label>
    <label>Vertragsende <input name="ends_on" type="date" value="${text('ends_on')}"></label>
    <label>Begründung <textarea name="reason" rows="2" maxlength="2000">${text('reason')}</textarea></label>
    <p><small>Person: Pflicht bei Ausgliederung und IKT-Dienstleistung. Ausstieg: Pflicht bei wichtigen Aufgaben. Beschluss: Pflicht bei wichtigen Ausgliederungen. Begründung: Pflicht bei „Weder noch“.</small></p>
    <button class="primary-button">Speichern</button></form>`;
}

export function providerPanel(data) {
  const card = (item) => `<article class="application-card"><h3>${escapeHtml(item.title)} ${item.ended ? '<span class="badge">Beendet</span>' : ''}</h3><p>${escapeHtml(item.service)}</p>
    <p>${escapeHtml([item.kind_label, item.important && 'wichtige Aufgabe', item.person && `beauftragt: ${item.person}`, item.contract, item.ends_on && `bis ${dayOf(item.ends_on)}`].filter(Boolean).join(' · '))}</p>
    ${item.notice_needed ? '<p><strong>Der Aufsicht noch nicht angezeigt.</strong> Die App sendet nichts.</p>' : ''}<details><summary>Ändern</summary>${providerForm(item, data)}</details></article>`;
  const unrated = (item) => `<article class="application-card"><h3>${escapeHtml(item.title)} <span class="badge">${item.used ? 'Im Einsatz, nicht eingestuft' : 'Ausgeschaltet'}</span></h3><p>${escapeHtml(item.service)}</p>
    <details><summary>Einstufen</summary>${providerForm(item, data)}</details></article>`;
  return `<section class="detail-panel"><h2>Dienstleister</h2><div class="application-list">${data.providers.map(card).join('')}${data.unrated.map(unrated).join('')}</div>
    <details><summary>Weiteren Dienstleister eintragen</summary>${providerForm(null, data)}</details></section>`;
}

export function systemPanel({ systems, changes }) {
  const parts = [
    ['Datenbanken und Ordner', ['Name', 'Inhalt', 'Stand'], [...systems.databases.map((item) => [item.file, item.purpose, item.present ? `${item.tables} Tabellen` : 'Noch nicht angelegt']),
      ...systems.folders.map((item) => [item.name, item.purpose, item.saved ? 'Wird gesichert' : 'Wird nicht gesichert'])]],
    ['Eigene Schnittstellen', ['Bereich', 'Lesen', 'Schreiben', 'Zugang'], systems.inbound.map((item) => [item.area, item.read, item.write, item.access])],
    ['Verbindungen nach außen', ['Ziel', 'Adresse', 'Daten', 'Einstellung'], systems.outbound.map((item) => [item.name, item.address, item.data, item.switch])],
    ['Programme und Pakete', ['Name', 'Verlangt', 'Vorhanden'], systems.dependencies.map((item) => [item.name, item.requirement, item.installed ?? 'Nicht installiert'])],
    ['Einstellungen', ['Name', 'Gesetzt'], systems.settings.map((item) => [item.name, item.set ? 'Ja' : 'Nein'])],
  ];
  return `<section class="detail-panel"><h2>Systemverzeichnis</h2><p>Es entsteht aus Programm und Konfiguration. ${changes.length ? `Letzte gespeicherte Änderung: ${momentOf(changes[0].recorded_at)}.` : 'Es ist noch kein Stand gespeichert.'}</p>
    ${parts.map(([title, heads, rows]) => `<details><summary>${title} (${rows.length})</summary>${table(heads, rows)}</details>`).join('')}</section>`;
}

export function itOperationsView(data) {
  return `${data.problems.length ? `<section class="detail-panel"><h2>Zu klären</h2><ul>${data.problems.map((item) => `<li><strong>${escapeHtml(item.title)}:</strong> ${escapeHtml(item.reason)}</li>`).join('')}</ul></section>` : ''}
    ${backupPanel(data)}${planPanel(data)}${providerPanel(data)}${systemPanel(data)}`;
}

/** Pfad und Inhalt zu einem abgeschickten Formular. */
export function itOperationsRequest(dataset, values) {
  const text = (name) => values.get(name)?.trim() || null;
  if ('plan' in dataset) return ['/api/internal/governance/resolutions', { kind: 'emergency', title: text('title'), content: text('content') }];
  const body = Object.fromEntries(['kind', 'person', 'contract', 'exit_plan', 'notified_on', 'ends_on', 'reason'].map((name) => [name, text(name)]));
  const resolution = text('resolution_id');
  return [`${BASE}/providers`, { ...body, important: values.get('important') !== null, resolution_id: resolution && Number(resolution),
    ...(dataset.provider ? { code: dataset.provider } : { title: text('title'), service: text('service') }) }];
}

export async function mountItOperations(root) {
  root.innerHTML = `<div class="page-heading"><h1>IT-Betrieb</h1><p>Sicherungen, Notfallplan, Dienstleister und alle Systeme.</p></div><p role="status" aria-live="polite"></p><div data-content></div>`;
  const status = root.querySelector('[role="status"]'), content = root.querySelector('[data-content]');
  const load = async () => { content.innerHTML = itOperationsView(await request(BASE)); };
  content.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.target.querySelector('button');
    button.disabled = true;
    try {
      const { provider } = await request(...itOperationsRequest(event.target.dataset, new FormData(event.target)));
      await load();
      status.textContent = provider ? `${provider.title}: gespeichert.` : 'Notfallplan zur Abstimmung vorgelegt.';
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
    window.scrollTo(0, 0);
  });
  try { await load(); } catch (error) { status.textContent = error.message; }
}
