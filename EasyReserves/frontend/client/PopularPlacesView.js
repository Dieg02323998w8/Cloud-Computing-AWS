import { BaseView } from '../shared/BaseView.js';
import { html } from '../shared/dom.js';

export class PopularPlacesView extends BaseView {
  get title() { return 'Sitios populares'; }

  async load() { this.items = (await this.api.get('/client/popular-places')).items; }

  template() {
    const total = this.items.reduce((n, p) => n + p.events, 0);
    return html`<div class="client-page-intro"><h1>Sitios populares</h1><p>Ciudades con más eventos y reservas registradas en EasyReserves.</p></div>
      <div class="client-place-summary"><div><b>${this.items.length}</b><span>ciudades</span></div><div><b>${total}</b><span>eventos</span></div><div><b>${this.items.reduce((n, p) => n + p.reservations, 0)}</b><span>reservas</span></div></div>
      <div class="client-place-grid" id="places">${this.items.map((p) => html`<article class="client-place-card" data-city="${p.city}"><div class="client-place-photo"><span>${p.events} eventos</span></div>
        <div class="client-place-info"><h3>${p.city}</h3><p>${p.reservations} reservas · ${p.country || ''}</p>
        <a class="primary link-as-button" href="#/events?city=${encodeURIComponent(p.city)}">Ver eventos</a></div></article>`)}</div>
      ${this.items.length ? '' : html`<div class="empty">Aún no hay actividad registrada.</div>`}
      <p class="fx-note">Estadísticas de actividad dentro de EasyReserves, no de afluencia externa.</p>`;
  }
}
