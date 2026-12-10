import { DashboardView } from './DashboardView.js';
import { EventFormView } from './EventFormView.js';
import { EventManageView } from './EventManageView.js';
import { ProvidersView } from './ProvidersView.js';

export const nav = [
  { path: '/', label: 'Panel' }, { path: '/events/new', label: 'Crear evento' }, { path: '/providers', label: 'Proveedores' },
  { path: '/ledger', label: 'Contabilidad' }, { path: '/admins', label: 'Administradores', ownerOnly: true },
  { path: '/audit', label: 'Historial' }, { path: '/profile', label: 'Perfil' },
];
export const home = '/';

export function routes() {
  return [
    { path: '/', view: DashboardView }, { path: '/events/new', view: EventFormView }, { path: '/events/:id/manage', view: EventManageView },
    { path: '/events/:id/edit', view: EventFormView }, { path: '/providers', view: ProvidersView },
  ];
}
