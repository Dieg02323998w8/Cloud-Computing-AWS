import { BaseView } from '../shared/BaseView.js';
import { html, option, table } from '../shared/dom.js';
import { CURRENCIES } from '../shared/GeoService.js';

export class AccommodationsView extends BaseView {
  get title() { return 'Alojamientos'; }

  async load() { this.items = (await this.api.get('/lodging/accommodations')).items; }

  template() {
    return html`<h1>Alojamientos</h1>
      <form class="panel" data-submit="create"><h3>Registrar alojamiento</h3><div class="fields">
        <div class="field"><label for="lName">Nombre</label><input id="lName" required></div>
        <div class="field"><label for="lRate">Tarifa por noche</label><input id="lRate" inputmode="decimal" required></div>
        <div class="field"><label for="lCurrency">Moneda</label><select id="lCurrency">${CURRENCIES.map((c) => option(c, c, c === (this.ctx.profile.base_currency || 'COP')))}</select></div>
        <div class="field"><label for="lCapacity">Capacidad (personas por unidad)</label><input id="lCapacity" type="number" min="1" required></div>
        <div class="field"><label for="lServices">Servicios (separados por coma)</label><input id="lServices"></div></div>
        <div class="field"><label for="lDesc">Descripción</label><textarea id="lDesc"></textarea></div>
        <button class="primary" type="submit">Guardar alojamiento</button></form>
      ${table(['Nombre', 'Tarifa', 'Capacidad', 'Zona', 'Estado', ''], this.items.map((a) => [a.name, this.fmt.money(a.rate, a.currency), a.capacity, a.zone, this.fmt.status(a.status),
        html`<div class="table-actions"><button class="secondary" data-action="toggle" data-id="${a.id}" data-status="${a.status}">${a.status === 'PUBLISHED' ? 'Retirar de la venta' : 'Publicar'}</button>
        <button class="danger-button" data-action="remove" data-id="${a.id}">Eliminar</button></div>`]), { empty: 'Aún no registras alojamientos.' })}`;
  }

  async submit_create() {
    await this.api.post('/lodging/accommodations', { name: this.value('#lName'), rate: this.value('#lRate'), currency: this.value('#lCurrency'), capacity: Number(this.value('#lCapacity')),
      services: this.value('#lServices').split(',').map((s) => s.trim()).filter(Boolean), description: this.value('#lDesc') });
    this.ctx.toast.success('Alojamiento guardado.'); await this.reload();
  }

  async on_toggle(el) { await this.api.put(`/lodging/accommodations/${el.dataset.id}`, { published: el.dataset.status !== 'PUBLISHED' }); await this.reload(); }

  async on_remove(el) { await this.api.delete(`/lodging/accommodations/${el.dataset.id}`); await this.reload(); }
}
