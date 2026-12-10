import { BaseView } from './BaseView.js';
import { html } from './dom.js';
import { eventCard } from '../client/cards.js';

export class PublicHome extends BaseView {
  get title() { return 'Inicio'; }

  async load() { this.events = (await this.api.get('/events', { order: 'popularity' })).items.slice(0, 6); }

  template() {
    return html`<section class="hero"><h1>Descubre y reserva actividades al aire libre</h1>
      <p>Compara eventos, arma tu paquete con hospedaje y transporte, y recibe tu confirmación por correo.</p>
      <div class="actions"><a class="client-cta link-as-button" href="#/events">Explorar eventos</a>
      <a class="client-ghost-cta link-as-button" id="heroRegister" href="#/auth?tab=register">Crear cuenta</a></div></section>
      <section class="section"><h2>Eventos destacados</h2>
      ${this.events.length ? html`<div class="grid client-event-grid">${this.events.map((e) => eventCard(this.fmt, e))}</div>`
        : html`<div class="empty">Aún no hay eventos publicados.</div>`}</section>`;
  }
}
