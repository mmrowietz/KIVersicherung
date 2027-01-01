/** Prüfliste der Tarifvorschläge und gesammelte Bestätigung der Leistungen. Gespeichert wird nur, was eine Person absendet. */
import { escapeHtml } from '../shared/claims.mjs';
import { dayOf } from '../shared/dates.mjs';

const external = (url, label) => `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label)}</a>`;
const field = (label, input) => `<label>${label} ${input}</label>`;
const hidden = (name, value) => `<input type="hidden" name="${name}" value="${escapeHtml(value)}">`;

/** Teilen sich mehrere Gesellschaften die Website, wählt die Person. Nur ein einziger Anbieter ist vorbelegt. */
export function providerField(candidates, { required = true, chosen = '' } = {}) {
  if (!candidates.length) return required ? field('Anbieter', '<input name="provider" maxlength="300" required>') : '';
  const single = candidates.length === 1 ? candidates[0].entry : chosen;
  return field('Anbieter', `<select name="entry"${required ? ' required' : ''}>${candidates.length > 1 || !required ? `<option value="">${required ? 'Bitte wählen' : 'Nicht verknüpfen'}</option>` : ''}${
    candidates.map((item) => `<option value="${escapeHtml(item.entry)}"${item.entry === single ? ' selected' : ''}>${escapeHtml(item.name)}${item.declares ? '' : ' (ohne gemeldete Privathaftpflicht)'}</option>`).join('')}</select>`);
}

function suggestionCard(item, products) {
  const action = `data-claim="suggestions/${Number(item.id)}/decisions"`;
  return `<article class="application-card"><h3>${escapeHtml(item.name)}</h3>
    <p>${external(item.url, item.url)}<br>Erkannt als: ${escapeHtml(item.basis)}. Eindeutige Leistungen: ${Number(item.known)} von ${Number(item.topics)}.<br>Fundstelle: ${escapeHtml(item.excerpt)}<br>
      <small>Abruf vom ${escapeHtml(dayOf(item.fetched_at))}, Regel ${escapeHtml(item.rules)}</small></p>
    ${item.gone ? '<p><strong>Die Seite nennt diesen Tarif im neuesten Inhalt nicht mehr.</strong></p>' : ''}
    <form class="application-form" ${action}>${hidden('decision', 'new')}${field('Tarif', `<input name="name" maxlength="120" value="${escapeHtml(item.name)}" required>`)}${providerField(item.candidates)}<button class="primary-button">Als neuen Tarif übernehmen</button></form>
    ${products.length ? `<details><summary>Einem eingetragenen Tarif zuordnen</summary><form class="application-form" ${action}>${hidden('decision', 'assign')}
      ${field('Tarif', `<select name="product_id" required><option value="">Bitte wählen</option>${products.map((product) => `<option value="${Number(product.id)}">${escapeHtml(product.label)}</option>`).join('')}</select>`)}${providerField(item.candidates, { required: false })}<button class="primary-button">Zuordnen</button></form></details>` : ''}
    <details><summary>Ablehnen</summary><form class="application-form" ${action}>${hidden('decision', 'reject')}${field('Begründung', '<input name="reason" maxlength="300" value="Kein Tarif" required>')}<button class="primary-button">Ablehnen</button></form></details></article>`;
}

function adoptionNote({ quality, automatic = [] }) {
  if (!quality) return '';
  const found = automatic.map((item) => `<li><a href="#/market-products/${Number(item.product_id)}">${escapeHtml(item.provider)}, ${escapeHtml(item.name)}</a> – automatisch erkannt</li>`).join('');
  return `<p class="scope-note">Geprüfte Vorschläge: ${Number(quality.reviewed)} von ${Number(quality.needed)}, davon ${Number(quality.errors)} falsch. ${quality.active
    ? 'Eindeutige Tarife übernimmt die Regel selbst.' : `Die Regel übernimmt erst ab ${Number(quality.needed)} mit höchstens ${Number(quality.error_percent)} Prozent Fehlern.`}</p>${
    found ? `<h3>Automatisch erkannt</h3><ul>${found}</ul>` : ''}`;
}

export function suggestionList(state) {
  const gone = state.gone.map((item) => `<li><a href="#/market-products/${Number(item.product_id)}">${escapeHtml(item.provider)}, ${escapeHtml(item.name)}</a>: Die Seite nennt den Tarif nicht mehr. Er bleibt gespeichert, bitte prüfen.</li>`).join('');
  return `<h2>Tarifvorschläge (${state.open.length})</h2><p class="scope-note">Nach festen Regeln auf abgerufenen Produktseiten erkannt. Ein Vorschlag wird erst durch Ihre Entscheidung zum Tarif. Die Leistungen bestätigen Sie danach beim Tarif.</p>
    ${adoptionNote(state)}${gone ? `<h3>Nicht mehr auf der Seite</h3><ul>${gone}</ul>` : ''}${state.open.map((item) => suggestionCard(item, state.products)).join('') || '<p>Kein Vorschlag offen. Vorschläge entstehen, wenn Seiten freigegebener Quellen abgerufen werden. Quellen stehen unter <a href="#/market">Marktvergleich</a>.</p>'}`;
}

/** Verknüpfung mit einem Anbieter aus dem Verzeichnis, auch nachträglich. */
export function linkPanel(product) {
  const linked = product.provider_link;
  const others = (product.candidates || []).filter((item) => item.entry !== linked?.entry);
  return `<p>${linked ? `Anbieter im Verzeichnis: <strong>${escapeHtml(linked.name)}</strong>` : 'Noch mit keinem Anbieter aus dem Verzeichnis verknüpft.'}</p>${
    others.length ? `<details><summary>${linked ? 'Anderen Anbieter wählen' : 'Mit Anbieter verknüpfen'}</summary><form class="application-form" data-claim="products/${Number(product.id)}/providers">${providerField(others)}<button class="primary-button">Verknüpfen</button></form></details>` : ''}`;
}

/** Eine Zeile je Thema. Ein unklarer Vorschlag ersetzt keine vorhandene Angabe, ohne Fundstelle ist nichts vorbelegt. */
export function confirmForm(product, topics, states) {
  const found = product.suggested;
  if (!found) return '';
  if (found.gone) return '<section class="detail-panel"><h2>Vorgeschlagene Leistungen</h2><p>Die Seite nennt diesen Tarif im neuesten Inhalt nicht mehr. Der Tarif bleibt gespeichert, bitte prüfen.</p></section>';
  if (!Object.keys(found.values).length) return '<section class="detail-panel"><h2>Vorgeschlagene Leistungen</h2><p>Zu diesem Tarif ließ sich keine Leistung eindeutig zuordnen. Bitte die Textstellen der Seite prüfen und Leistungen von Hand erfassen.</p></section>';
  const known = new Set(product.values.map((value) => value.topic));
  const rows = topics.map((topic) => {
    const item = found.values[topic.key], key = escapeHtml(topic.key);
    const chosen = item && !(item.state === 'unknown' && known.has(topic.key)) ? item.state : '';
    return `<tr><th scope="row">${escapeHtml(topic.label)}${item ? '<br><small>Vorschlag</small>' : ''}</th><td>${item ? escapeHtml(item.text || 'Leere Zelle') : 'Keine Zeile gefunden'}</td>
      <td><select name="state:${key}" aria-label="Angabe zu ${escapeHtml(topic.label)}"><option value="">Nicht speichern</option>${Object.entries(states).map(([state, label]) => `<option value="${escapeHtml(state)}"${state === chosen ? ' selected' : ''}>${escapeHtml(label)}</option>`).join('')}</select></td>
      <td><input name="limit:${key}" inputmode="decimal" maxlength="15" aria-label="Grenze in EUR zu ${escapeHtml(topic.label)}" value="${escapeHtml((item?.limit || '').replace('.', ','))}"></td>
      <td><input name="location:${key}" maxlength="200" aria-label="Fundstelle zu ${escapeHtml(topic.label)}" value="${escapeHtml(item?.location || '')}"></td></tr>`;
  }).join('');
  return `<section class="detail-panel"><h2>Vorgeschlagene Leistungen</h2><p class="scope-note">Noch nicht gespeichert. Aus der ${external(found.url, 'Seite des Anbieters')}, Abruf vom ${escapeHtml(dayOf(found.fetched_at))}, Regel ${escapeHtml(found.rules)}. Bitte am Original prüfen. „Nicht bekannt“ heißt nicht „nicht versichert“.</p>
    <form data-claim="products/${Number(product.id)}/value-sets">${hidden('source_id', found.source_id)}${hidden('url', found.url)}${hidden('read_on', found.read_on)}${hidden('snapshot_id', found.snapshot_id)}
    <div class="db-scroll market-table" tabindex="0" role="region" aria-label="Vorgeschlagene Leistungen"><table><thead><tr><th scope="col">Fall</th><th scope="col">Text der Seite</th><th scope="col">Angabe</th><th scope="col">Grenze in EUR</th><th scope="col">Fundstelle</th></tr></thead><tbody>${rows}</tbody></table></div>
    <button class="primary-button">Alle Angaben bestätigen und speichern</button></form></section>`;
}

/** Formularfelder je Thema werden zu einer Liste. Zeilen ohne Angabe entfallen. */
export function confirmBody(form) {
  const fields = Object.fromEntries(form);
  const values = Object.keys(fields).filter((name) => name.startsWith('state:') && fields[name]).map((name) => {
    const topic = name.slice(6), limit = fields[`limit:${topic}`].trim().replace(',', '.');
    return { topic, state: fields[name], location: fields[`location:${topic}`].trim(), ...(fields[name] === 'insured' && limit ? { limit } : {}) };
  });
  return { source_id: Number(fields.source_id), url: fields.url, read_on: fields.read_on, snapshot_id: Number(fields.snapshot_id), values };
}
