export function parseRoute(hash) {
  const path = hash.replace(/^#\/?/, '').replace(/\/$/, '');
  if (!path || path === 'overview') return { page: 'overview' };
  if (path === 'processes') return { page: 'processes' };
  if (path === 'processes/vorgaenge') return { page: 'events' };
  const event = /^processes\/vorgaenge\/([a-z0-9_]+)$/.exec(path);
  if (event) return { page: 'event', id: event[1] };
  const state = /^processes\/vorgaenge\/zustand\/([a-z_]+\.[a-z_]+)$/.exec(path);
  if (state) return { page: 'event-state', id: state[1] };
  const process = /^processes\/([a-z0-9-]+)$/.exec(path);
  if (process) return { page: 'process', id: process[1] };
  if (path === 'database') return { page: 'database' };
  if (path === 'architecture') return { page: 'architecture' };
  if (path === 'applications') return { page: 'applications' };
  if (path === 'policies') return { page: 'policies' };
  if (path === 'premium-adjustments') return { page: 'premium-adjustments' };
  if (path === 'event-reviews') return { page: 'event-reviews' };
  if (path === 'death-reports') return { page: 'death-reports' };
  if (path === 'transfers') return { page: 'transfers' };
  if (path === 'oversight') return { page: 'oversight' };
  if (path === 'bank') return { page: 'bank' };
  if (path === 'worklist') return { page: 'worklist' };
  const report = /^reports(?:\/(\d+))?$/.exec(path);
  if (report) return report[1] ? { page: 'reports', id: report[1] } : { page: 'reports' };
  if (path === 'governance') return { page: 'governance' };
  const incident = /^incidents(?:\/(\d+))?$/.exec(path);
  if (incident) return incident[1] ? { page: 'incidents', id: incident[1] } : { page: 'incidents' };
  if (path === 'it-operations') return { page: 'it-operations' };
  if (path === 'data-protection') return { page: 'data-protection' };
  const disclosure = /^disclosure-cases(?:\/(\d+))?$/.exec(path);
  if (disclosure) return disclosure[1] ? { page: 'disclosure-cases', id: disclosure[1] } : { page: 'disclosure-cases' };
  const injury = /^injuries(?:\/([\w-]+))?$/.exec(path);
  if (injury) return injury[1] ? { page: 'injuries', id: injury[1] } : { page: 'injuries' };
  const recourse = /^recourse(?:\/(\d+))?$/.exec(path);
  if (recourse) return recourse[1] ? { page: 'recourse', id: recourse[1] } : { page: 'recourse' };
  if (path === 'product-approval') return { page: 'product-approval' };
  if (path === 'decision-reasons') return { page: 'decision-reasons' };
  const file = /^(claims|disputes|recoveries|mailbox)(?:\/([\w-]+))?$/.exec(path);
  if (file) return file[2] ? { page: file[1], id: file[2] } : { page: file[1] };
  const staff = /^staff-tasks(?:\/([a-z-]+))?$/.exec(path);
  if (staff) return { page: 'staff-tasks', id: staff[1] };
  if (path === 'project-status') return { page: 'project-status' };
  if (path === 'ai-models') return { page: 'ai-models' };
  if (path === 'deliveries') return { page: 'deliveries' };
  if (path === 'experiments') return { page: 'experiments' };
  if (path === 'market') return { page: 'market' };
  if (path === 'product-development') return { page: 'product-development' };
  const marketProduct = /^market-products(?:\/(\d+))?$/.exec(path);
  if (marketProduct) return { page: 'market-products', id: marketProduct[1] };
  if (path === 'market-landscape') return { page: 'market-landscape' };
  if (path === 'legal/aktualisierung') return { page: 'legal', updates: true };
  if (path === 'legal/ki-agent') return { page: 'legal', agent: true };
  if (path === 'legal/ki-wege') return { page: 'legal', aiPaths: true };
  if (path === 'legal/ki-freigaben') return { page: 'legal', aiReleases: true };
  if (path === 'legal/testfaelle') return { page: 'legal', testCases: true };
  const prediction = /^legal\/ki-agent\/vorhersage\/(\d+)$/.exec(path);
  if (prediction) return { page: 'legal', agent: true, id: prediction[1] };
  const review = /^legal\/pruefungen(?:\/(\d+))?$/.exec(path);
  if (review) return { page: 'legal', reviews: true, id: review[1] };
  const opinion = /^legal\/gutachten(?:\/([A-Z]\d{1,2}))?$/.exec(path);
  if (opinion) return { page: 'legal', opinions: true, id: opinion[1] };
  if (path === 'legal/interpretationen') return { page: 'legal', interpretations: true };
  const decision = /^legal\/entscheidungen(?:\/([\w.-]+))?$/.exec(path);
  if (decision) return { page: 'legal', decisions: true, id: decision[1] };
  const position = /^legal\/aufsicht(?:\/([a-z0-9-]+))?$/.exec(path);
  if (position) return { page: 'legal', positions: true, id: position[1] };
  const legal = /^legal(?:\/([a-z0-9-]+)(?:\/stand\/(\d{4}-\d{2}-\d{2})|\/([a-z0-9-]+))?)?$/.exec(path);
  if (legal) return { page: 'legal', act: legal[1], on: legal[2], key: legal[3] };
  if (path === 'automation') return { page: 'automation' };
  if (path === 'modules') return { page: 'modules' };
  const match = /^module\/([a-z0-9-]+)$/.exec(path);
  if (match) return { page: 'module', id: match[1] };
  return { page: 'not-found' };
}

export function processHref(id) {
  return '#/processes/' + encodeURIComponent(id);
}

export function eventHref(code) {
  return '#/processes/vorgaenge' + (code ? '/' + encodeURIComponent(code) : '');
}

/** Seite eines Zustands, etwa ``application.identity_review``. */
export function stateHref(subject, state) {
  return `${eventHref()}/zustand/${encodeURIComponent(subject)}.${encodeURIComponent(state)}`;
}

export function moduleHref(id) {
  return '#/module/' + encodeURIComponent(id);
}

export function findModule(modules, id) {
  return modules.find((module) => module.id === id);
}

export function filterModules(modules, category, query) {
  const term = query.trim().toLocaleLowerCase('de');
  return modules.filter((module) => {
    const matchesCategory = category === 'all' || module.category === category;
    const text = [module.name, module.description, ...module.responsibilities, ...(module.functions || []), ...module.connectsTo,
      ...(module.processes || []).map(p => p.title),
      ...(module.objects || []).flatMap(o => [o.name, ...o.properties.flatMap(p => [p.name, p.description])]),
      ...(module.restrictions || []).flatMap(r => [r.role, r.description])]
      .join(' ').toLocaleLowerCase('de');
    return matchesCategory && (!term || text.includes(term));
  });
}
