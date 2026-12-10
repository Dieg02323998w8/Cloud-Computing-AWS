import { BaseView } from '../shared/BaseView.js';
import { html, option } from '../shared/dom.js';
import { CATEGORIES } from '../shared/constants.js';
import { eventCard } from './cards.js';

/** Catalogo publico: busqueda combinada por texto, categoria, ciudad y precio, con orden por fecha, precio o popularidad. */
export class EventsView extends BaseView {
  get title() { return 'Eventos'; }

  get isClient() { return this.ctx.profile?.role === 'CLIENT'; }

  async load() {
    this.f = { q: this.query.q || '', category: this.query.category || '', city: this.query.city || '', min: this.query.min || '', max: this.query.max || '', order: this.query.order || 'date' };
    const r = await this.api.get('/events', { q: this.f.q, category: this.f.category, city: this.f.city, min_price: this.f.min, max_price: this.f.max, order: this.f.order });
    this.items = r.items;
    this.favs = new Set();
    if (this.isClient) this.favs = new Set((await this.api.get('/client/favorites')).items.map((e) => e.id));
  }

  template() {
    const f = this.f;
    return html`<div class="client-page-intro"><h1>Eventos</h1><p>Encuentra actividades por categoría, ciudad y precio.</p></div>
      <form class="client-event-tools" data-submit="search" id="eventFilters">
        <label class="client-searchbox"><span aria-hidden="true">⌕</span><input id="fQ" type="search" placeholder="Buscar por nombre, ciudad o categoría" value="${f.q}"></label>
        <select id="fCategory" aria-label="Categoría"><option value="">Todas las categorías</option>${CATEGORIES.map((c) => option(c, c, c === f.category))}</select>
        <input id="fCity" placeholder="Ciudad" value="${f.city}" aria-label="Ciudad">
        <input id="fMin" class="client-price" type="number" min="0" placeholder="Precio mín." value="${f.min}" aria-label="Precio mínimo">
        <input id="fMax" class="client-price" type="number" min="0" placeholder="Precio máx." value="${f.max}" aria-label="Precio máximo">
        <select id="fOrder" aria-label="Ordenar por"><option value="date"${f.order === 'date' ? ' selected' : ''}>Fecha</option><option value="price"${f.order === 'price' ? ' selected' : ''}>Precio</option><option value="popularity"${f.order === 'popularity' ? ' selected' : ''}>Popularidad</option></select>
        <button class="primary" type="submit">Buscar</button></form>
      <div class="client-results-heading"><b id="resultCount">${this.items.length} eventos</b></div>
      ${this.items.length ? html`<div class="grid client-event-grid">${this.items.map((e) => eventCard(this.fmt, e, { favorite: this.isClient ? this.favs.has(e.id) : null }))}</div>`
        : html`<div class="empty client-empty-state" id="noResults"><h3>No encontramos eventos</h3><p>Prueba con otros filtros.</p></div>`}`;
  }

  async submit_search() {
    this.f = { q: this.value('#fQ'), category: this.value('#fCategory'), city: this.value('#fCity'), min: this.value('#fMin'), max: this.value('#fMax'), order: this.value('#fOrder') };
    this.ctx.router.navigate('/events', this.f);
  }

  async on_fav(el) {
    const id = el.dataset.id;
    if (this.favs.has(id)) { await this.api.delete('/client/favorites', { event_id: id }); this.favs.delete(id); }
    else { await this.api.put('/client/favorites', { event_id: id }); this.favs.add(id); }
    this.paint();
  }
}
