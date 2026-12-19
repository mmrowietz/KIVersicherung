// Geplanter Datenbestand für die grafische Übersicht.
export const entities = [
  { id: 'customers', name: 'Kunden', table: 'customers', fields: 'ID, Name, Kundentyp', module: 'customers', x: 30, y: 60 },
  { id: 'products', name: 'Produkte', table: 'products', fields: 'ID, Produktname', module: 'products', x: 710, y: 60 },
  { id: 'tariffs', name: 'Tarife', table: 'tariffs', fields: 'ID, Produkt-ID, Version', module: 'products', x: 710, y: 205 },
  { id: 'offers', name: 'Angebote', table: 'offers', fields: 'ID, Kunde, Tarif, Status', module: 'offers', x: 365, y: 205 },
  { id: 'policies', name: 'Policen', table: 'policies', fields: 'ID, Kunde, Tarif, Status', module: 'policies', x: 365, y: 355 },
  { id: 'claims', name: 'Schäden', table: 'claims', fields: 'ID, Police, Meldedatum', module: 'claims', x: 30, y: 495 },
  { id: 'versions', name: 'Policenversionen', table: 'policy_versions', fields: 'ID, Police, Version', module: 'policies', x: 710, y: 495 },
];

export const relationships = [
  { from: 'customers', to: 'offers', label: 'Kunde erhält Angebote', path: 'M230 96 H295 V241 H365' },
  { from: 'customers', to: 'policies', label: 'Kunde hält Policen', path: 'M180 132 V340 H395 V355' },
  { from: 'products', to: 'tariffs', label: 'Produkt enthält Tarife', path: 'M810 132 V205' },
  { from: 'tariffs', to: 'offers', label: 'Tarif ist Grundlage für Angebote', path: 'M710 241 H565' },
  { from: 'tariffs', to: 'policies', label: 'Tarif ist Grundlage für Policen', path: 'M810 277 V320 H520 V355' },
  { from: 'offers', to: 'policies', label: 'Angebotsreferenz ist optional', path: 'M465 277 V355', optional: true },
  { from: 'policies', to: 'claims', label: 'Police hat Schäden', path: 'M365 420 H280 V531 H230' },
  { from: 'policies', to: 'versions', label: 'Police hat Versionen', path: 'M565 410 H810 V495' },
];
