import { parseRoute } from '../navigation.mjs';
import { productFragment } from './product-navigation.mjs';

export const AREAS = {
  public: { path: '/', title: 'Öffentlicher Auftritt' },
  customer: { path: '/kundenportal', title: 'Kundenportal' },
  internal: { path: '/intern', title: 'Interne Steuerung' },
  technical: { path: '/technik', title: 'Technischer Arbeitsplatz' },
  admin: { path: '/verwaltung', title: 'Kontenverwaltung' },
};

export function areaLocation(pathname, hash = '') {
  const path = pathname.replace(/\/$/, '') || '/';
  const area = Object.keys(AREAS).find((key) => AREAS[key].path === path);
  if (!area) return { area: 'missing' };
  const fragment = hash.replace(/^#\/?/, '').replace(/\/$/, '');
  if (area === 'public') {
    if (['', 'start', 'produkte', 'antrag', 'nachweis', 'widerruf', 'todesfall', 'uebernahme', 'zugang'].includes(fragment)) return { area, page: fragment || 'start' };
    const offer = /^angebot\/([0-9a-f-]{36})$/.exec(fragment);
    if (offer) return { area, page: 'angebot', selection: [offer[1]] };
    const product = productFragment(fragment);
    if (product) return { area, page: product.page === 'product-catalog' ? 'produkte' : 'antrag', selection: product.selection };
    const legacy = parseRoute(hash);
    if (legacy.page !== 'not-found') {
      const technical = ['project-status', 'ai-models', 'database', 'architecture', 'automation', 'processes', 'process', 'events', 'event', 'event-state', 'module', 'modules', 'staff-tasks'].includes(legacy.page);
      return { area, redirect: (technical ? '/technik' : '/intern') + hash };
    }
    return { area, page: 'not-found' };
  }
  if (area === 'customer') return { area, page: ['', 'policies', 'claims', 'disputes', 'mailbox', 'profile'].includes(fragment) ? fragment || 'policies' : 'not-found' };
  if (area === 'admin') return { area, page: ['', 'accounts', 'erasure'].includes(fragment) ? fragment || 'accounts' : 'not-found' };
  if (area === 'technical') {
    const product = productFragment(fragment);
    if (product?.page === 'product-catalog') return { area, ...product };
  }
  if (area === 'internal' && /^(?:module|staff-tasks)(?:\/|$)/.test(fragment)) return { area, redirect: '/technik' + hash };
  if (area === 'internal' && /^work-(customers|products|law-compliance-reporting)$/.test(fragment)) {
    return { area, page: 'work', id: fragment.slice(5) };
  }
  const route = fragment ? parseRoute(hash) : { page: area === 'technical' ? 'architecture' : 'overview' };
  const allowed = area === 'technical'
    ? ['project-status', 'ai-models', 'architecture', 'database', 'automation', 'processes', 'process', 'events', 'event', 'event-state', 'modules', 'module', 'staff-tasks']
    : ['overview', 'worklist', 'applications', 'policies', 'claims', 'disputes', 'bank', 'recoveries', 'mailbox', 'premium-adjustments', 'deliveries', 'death-reports', 'transfers', 'event-reviews', 'decision-reasons', 'oversight', 'reports', 'governance', 'incidents', 'it-operations', 'data-protection', 'product-approval', 'injuries', 'recourse', 'disclosure-cases', 'market', 'market-products', 'market-landscape', 'product-development', 'experiments', 'legal'];
  return { area, ...route, page: allowed.includes(route.page) ? route.page : 'not-found' };
}
