import { EventsView } from './EventsView.js';
import { EventDetailView } from './EventDetailView.js';
import { HomeView } from './HomeView.js';
import { HistoryView } from './HistoryView.js';
import { TicketView } from './TicketView.js';
import { PopularPlacesView } from './PopularPlacesView.js';
import { RecommendationsView } from './RecommendationsView.js';

// Navegacion del cliente limitada a siete secciones.
export const nav = [
  { path: '/', label: 'Inicio' }, { path: '/events', label: 'Eventos' }, { path: '/places', label: 'Sitios populares' },
  { path: '/community', label: 'Comunidad' }, { path: '/recommendations', label: 'Recomendaciones' },
  { path: '/history', label: 'Mi historial' }, { path: '/profile', label: 'Perfil' },
];
export const home = '/';

export function routes() {
  return [
    { path: '/', view: HomeView }, { path: '/events', view: EventsView }, { path: '/events/:id', view: EventDetailView },
    { path: '/places', view: PopularPlacesView }, { path: '/recommendations', view: RecommendationsView },
    { path: '/history', view: HistoryView }, { path: '/tickets/:id', view: TicketView },
  ];
}
