import { ProviderDashboardView, ProviderLinksView, ProviderRequestsView } from '../shared/ProviderViews.js';
import { AccommodationsView } from './AccommodationsView.js';

const props = { service: 'lodging' };
export const nav = [
  { path: '/', label: 'Panel' }, { path: '/accommodations', label: 'Alojamientos' }, { path: '/links', label: 'Vinculaciones' },
  { path: '/requests', label: 'Solicitudes' }, { path: '/ledger', label: 'Contabilidad' }, { path: '/admins', label: 'Administradores', ownerOnly: true },
  { path: '/audit', label: 'Historial' }, { path: '/profile', label: 'Perfil' },
];
export const home = '/';

export function routes() {
  return [{ path: '/', view: ProviderDashboardView, props }, { path: '/accommodations', view: AccommodationsView },
    { path: '/links', view: ProviderLinksView, props }, { path: '/requests', view: ProviderRequestsView, props }];
}
