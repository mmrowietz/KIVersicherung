import { entities, relationships } from './architecture.mjs';
import { moduleHref } from './navigation.mjs';

function dataDiagram() {
  const lines = relationships.map((edge) =>
    '<path class="diagram-line' + (edge.optional ? ' optional' : '') + '" d="' + edge.path + '" marker-end="url(#diagram-arrow)"/>'
  ).join('');
  const nodes = entities.map((entity) =>
    '<a href="' + moduleHref(entity.module) + '" aria-label="' + entity.name + ', Modul öffnen">' +
    '<rect class="diagram-node" x="' + entity.x + '" y="' + entity.y + '" width="200" height="72" rx="12"/>' +
    '<text class="diagram-title" x="' + (entity.x + 14) + '" y="' + (entity.y + 28) + '">' + entity.name + '</text>' +
    '<text class="diagram-fields" x="' + (entity.x + 14) + '" y="' + (entity.y + 50) + '">' + entity.fields + '</text></a>'
  ).join('');
  return '<svg class="data-diagram" viewBox="0 0 940 600" role="group" aria-label="Geplante Beziehungen der Datenobjekte">' +
    '<defs><marker id="diagram-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M0 0 10 5 0 10z" fill="#648572"/></marker></defs>' + lines + nodes + '</svg>';
}

export function architectureView() {
  const names = Object.fromEntries(entities.map((entity) => [entity.id, entity.name]));
  const layers = [
    ['Webapp', 'Übersichten und Eingaben'],
    ['Backend API', 'Anfragen an Fachmodule weitergeben'],
    ['Fachmodule', 'Geschäftsregeln und Abläufe'],
    ['Datenzugriff', 'Repositorien und Transaktionen'],
    ['Datenbank', 'SQLite lokal, PostgreSQL später'],
  ];
  return '<div class="page-heading"><div class="eyebrow">Projektstruktur</div><h1>Datenarchitektur</h1>' +
    '<p>Geplanter Aufbau der Datenhaltung und Beziehungen zwischen den Fachobjekten.</p></div>' +
    '<section class="detail-panel"><div class="eyebrow">Systemübersicht</div><h2>Schichten des Backends</h2>' +
    '<div class="layer-flow">' + layers.map(([name, description], index) =>
      (index ? '<span class="layer-arrow" aria-hidden="true">→</span>' : '') +
      '<div class="layer-card"><strong>' + name + '</strong><small>' + description + '</small></div>'
    ).join('') + '</div><p class="panel-copy">SQLAlchemy ist für den Datenzugriff vorgesehen, Alembic für Schemaänderungen. Die Anbindung ist noch geplant.</p></section>' +
    '<section class="detail-panel"><div class="eyebrow">Fachliches Modell</div><h2>Beziehungen der Datenobjekte</h2>' +
    '<p class="panel-copy">Wähle ein Objekt, um das zugehörige Fachmodul zu öffnen. Die gestrichelte Verbindung ist optional.</p>' +
    '<div class="diagram-scroll">' + dataDiagram() + '</div>' +
    '<details class="relationship-details"><summary>Beziehungen als Liste</summary><ul>' +
    relationships.map((edge) => '<li><strong>' + names[edge.from] + ' → ' + names[edge.to] + '</strong> · ' + edge.label + '</li>').join('') +
    '</ul></details></section><p class="scope-note">Entwurfsstand · Die Datenbank und Migrationen sind noch nicht aktiv.</p>';
}
