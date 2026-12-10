import { BaseView } from '../shared/BaseView.js';
import { html } from '../shared/dom.js';
import { eventCard } from './cards.js';

export class HomeView extends BaseView {
  get title() { return 'Inicio'; }

  async load() { this.d = await this.api.get('/client/home'); }

  template() {
    const d = this.d; const b = d.summary.bookings;
    const tiles = [['/events', '🎟️', 'Eventos', 'Busca y reserva'], ['/places', '📍', 'Sitios populares', 'Ciudades con más actividad'],
      ['/community', '👥', 'Comunidad', 'Perfiles y seguidores'], ['/history', '🧾', 'Mi historial', 'Reservas y tiquetes']];
    return html`<section class="client-welcome-hero"><div class="client-hero-copy"><span class="client-eyebrow">TU PRÓXIMA AVENTURA</span>
      <h1 id="greeting">${d.greeting}</h1><p>Tienes ${b.CONFIRMED || 0} reservas confirmadas${b.WAITLIST ? ` y ${b.WAITLIST} en lista de espera` : ''}.</p></div></section>
      <div class="client-quick-stats"><article><div><b>${b.CONFIRMED || 0}</b><small>Confirmadas</small></div></article>
        <article><div><b>${d.summary.favorites}</b><small>Favoritos</small></div></article>
        <article><div><b>${d.summary.pending_service_requests}</b><small>Servicios pendientes</small></div></article></div>
      <div class="client-discovery-grid">${tiles.map(([p, i, t, s]) => html`<a class="discovery-tile card" href="#${p}"><span class="discovery-icon">${i}</span><b>${t}</b><small>${s}</small></a>`)}</div>
      <section class="client-section"><h2>Tus próximos eventos</h2>${d.upcoming.length
        ? html`<div class="client-history-list">${d.upcoming.map((u) => html`<div class="card"><b>${u.event}</b> · ${this.fmt.dateTime(u.date)} · ${u.quantity} personas · <code>${u.ticket_code}</code> <a href="#/tickets/${u.booking_id}">Ver tiquete</a></div>`)}</div>`
        : html`<div class="client-empty-state compact"><p>Aún no tienes reservas próximas.</p><a class="primary link-as-button" href="#/events">Explorar eventos</a></div>`}</section>
      <section class="client-section"><h2>Recomendado para ti</h2>${d.recommendations.length
        ? html`<div class="grid client-event-grid">${d.recommendations.map((e) => eventCard(this.fmt, e))}</div>`
        : html`<div class="empty">Sin recomendaciones por ahora.</div>`}</section>`;
  }
}
