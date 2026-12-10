import { ProviderDashboardView, ProviderLinksView, ProviderRequestsView } from '../shared/ProviderViews.js';
import { DriversView, VehiclesView } from './FleetViews.js';

const props = { service: 'transport' };
export const nav = [
  { path: '/', label: 'Panel' }, { path: '/vehicles', label: 'Vehículos' }, { path: '/drivers', label: 'Conductores' }, { path: '/links', label: 'Vinculaciones' },
  { path: '/requests', label: 'Solicitudes' }, { path: '/ledger', label: 'Contabilidad' }, { path: '/admins', label: 'Administradores', ownerOnly: true },
  { path: '/audit', label: 'Historial' }, { path: '/profile', label: 'Perfil' },
];
export const home = '/';

export function routes() {
  return [{ path: '/', view: ProviderDashboardView, props }, { path: '/vehicles', view: VehiclesView }, { path: '/drivers', view: DriversView },
    { path: '/links', view: ProviderLinksView, props }, { path: '/requests', view: ProviderRequestsView, props }];
}
