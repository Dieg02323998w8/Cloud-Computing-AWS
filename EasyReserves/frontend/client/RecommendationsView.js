import { BaseView } from '../shared/BaseView.js';
import { html } from '../shared/dom.js';
import { CATEGORIES } from '../shared/constants.js';
import { eventCard } from './cards.js';

export class RecommendationsView extends BaseView {
  get title() { return 'Recomendaciones'; }

  async load() {
    this.category = this.category || '';
    this.items = (await this.api.get('/client/recommendations', { category: this.category })).items;
    this.favorites = (await this.api.get('/client/favorites')).items;
    this.favIds = new Set(this.favorites.map((e) => e.id));
  }

  template() {
    return html`<div class="client-page-intro"><h1>Recomendaciones</h1><p>Según las categorías que ya reservaste (×4) y tu ciudad (×3).</p></div>
      <div class="client-category-pills pill-row"><button data-action="category" data-category="" class="${this.category ? '' : 'active'}">Todas</button>
        ${CATEGORIES.map((c) => html`<button data-action="category" data-category="${c}" class="${this.category === c ? 'active' : ''}">${c}</button>`)}</div>
      <div class="grid client-event-grid" id="recommendations">${this.items.map((e) => eventCard(this.fmt, e, { favorite: this.favIds.has(e.id) }))}</div>
      ${this.items.length ? '' : html`<div class="empty">No hay recomendaciones para este filtro.</div>`}
      <h2>Mis favoritos</h2>
      ${this.favorites.length ? html`<div class="grid client-event-grid" id="favorites">${this.favorites.map((e) => eventCard(this.fmt, e, { favorite: true }))}</div>` : html`<div class="empty">Aún no guardas favoritos.</div>`}`;
  }

  async on_category(el) { this.category = el.dataset.category; await this.reload(); }

  async on_fav(el) {
    if (this.favIds.has(el.dataset.id)) await this.api.delete('/client/favorites', { event_id: el.dataset.id });
    else await this.api.put('/client/favorites', { event_id: el.dataset.id });
    await this.reload();
  }
}
