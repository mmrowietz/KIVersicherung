import { processHref } from '../navigation.mjs';

const escape = (value) => String(value ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const states = { implemented: 'Fachlich umgesetzt', proposed: 'Vorschlag' };

export function moduleProfileView(module) {
  const processes = (module.processes || []).map(process =>
    '<li><a href="/technik' + processHref(process.id) + '">' + escape(process.title) + '</a><ul>' +
    process.steps.map(step => '<li>' + escape(step.title) + '</li>').join('') + '</ul></li>').join('');
  const objects = (module.objects || []).map(object =>
    '<article class="profile-object"><h3>' + escape(object.name) + '</h3><span class="badge">' +
    escape(states[object.state] || object.state) + '</span><dl class="profile-properties">' +
    object.properties.map(property => '<dt>' + escape(property.name) + '</dt><dd>' +
      escape(property.description) + '</dd>').join('') + '</dl></article>').join('');
  const restrictions = (module.restrictions || []).map(rule =>
    '<li><strong>' + escape(rule.role) + '</strong> <span class="badge">' +
    escape(states[rule.state] || rule.state) + '</span><p>' + escape(rule.description) + '</p></li>').join('');
  return '<section class="detail-panel"><div class="eyebrow">Verwendung</div><h2>Prozesse und Schritte</h2>' +
    (processes ? '<ul class="responsibilities">' + processes + '</ul>' : '<p>Kein Prozess im Katalog zugeordnet.</p>') +
    '<p class="scope-note">Die Zuordnung zeigt definierte Prozessschritte, deren Ausführung teilweise noch geplant ist.</p></section>' +
    '<section class="detail-panel"><div class="eyebrow">Datenmodell</div><h2>Objekte und Eigenschaften</h2>' +
    (objects || '<p>Keine Objekte beschrieben.</p>') + '</section>' +
    '<section class="detail-panel"><div class="eyebrow">Fachliche Nutzung</div><h2>Einschränkungen je Nutzerrolle</h2>' +
    '<p class="scope-note">Die Angaben beschreiben fachliche Vorgaben. Eine technische Durchsetzung je Rolle ist damit nicht bestätigt.</p>' +
    (restrictions ? '<ul class="responsibilities">' + restrictions + '</ul>' : '<p>Keine Vorgaben beschrieben.</p>') + '</section>';
}
