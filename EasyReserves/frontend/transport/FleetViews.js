import { BaseView } from '../shared/BaseView.js';
import { html, option, table } from '../shared/dom.js';
import { CURRENCIES } from '../shared/GeoService.js';

export class VehiclesView extends BaseView {
  get title() { return 'Vehículos'; }

  async load() { this.items = (await this.api.get('/transport/vehicles')).items; }

  template() {
    return html`<h1>Vehículos</h1>
      <form class="panel" data-submit="create"><h3>Registrar vehículo</h3><div class="fields">
        <div class="field"><label for="vType">Tipo</label><input id="vType" required></div>
        <div class="field"><label for="vCapacity">Capacidad de pasajeros</label><input id="vCapacity" type="number" min="1" required></div>
        <div class="field"><label for="vRate">Tarifa por servicio</label><input id="vRate" inputmode="decimal" required></div>
        <div class="field"><label for="vCurrency">Moneda</label><select id="vCurrency">${CURRENCIES.map((c) => option(c, c, c === (this.ctx.profile.base_currency || 'COP')))}</select></div></div>
        <button class="primary" type="submit">Guardar vehículo</button></form>
      ${table(['Tipo', 'Capacidad', 'Tarifa', 'Disponible', ''], this.items.map((v) => [v.type, v.capacity, this.fmt.money(v.rate, v.currency), v.available ? 'Sí' : 'No',
        html`<div class="table-actions"><button class="secondary" data-action="toggle" data-id="${v.id}" data-available="${v.available}">${v.available ? 'Marcar no disponible' : 'Marcar disponible'}</button><button class="danger-button" data-action="remove" data-id="${v.id}">Eliminar</button></div>`]),
      { empty: 'Aún no registras vehículos.' })}
      <p class="fx-note">Los servicios necesarios se calculan como techo(participantes ÷ capacidad del vehículo).</p>`;
  }

  async submit_create() {
    await this.api.post('/transport/vehicles', { type: this.value('#vType'), capacity: Number(this.value('#vCapacity')), rate: this.value('#vRate'), currency: this.value('#vCurrency') });
    this.ctx.toast.success('Vehículo guardado.'); await this.reload();
  }

  async on_toggle(el) { await this.api.put(`/transport/vehicles/${el.dataset.id}`, { available: el.dataset.available !== 'true' }); await this.reload(); }

  async on_remove(el) { await this.api.delete(`/transport/vehicles/${el.dataset.id}`); await this.reload(); }
}

export class DriversView extends BaseView {
  get title() { return 'Conductores'; }

  async load() {
    this.items = (await this.api.get('/transport/drivers')).items;
    this.vehicles = (await this.api.get('/transport/vehicles')).items;
  }

  template() {
    const vname = (id) => this.vehicles.find((v) => v.id === id)?.type || '—';
    return html`<h1>Conductores</h1>
      <form class="panel" data-submit="create"><h3>Registrar conductor</h3><div class="fields">
        <div class="field"><label for="dName">Nombre</label><input id="dName" required></div>
        <div class="field"><label for="dLicense">Licencia (dato personal)</label><input id="dLicense" required autocomplete="off"></div>
        <div class="field"><label for="dVehicle">Vehículo asignado</label><select id="dVehicle"><option value="">Sin asignar</option>${this.vehicles.map((v) => option(v.id, v.type, false))}</select></div></div>
        <button class="primary" type="submit">Guardar conductor</button></form>
      ${table(['Nombre', 'Licencia', 'Vehículo', 'Activo', ''], this.items.map((d) => [d.name, d.license, vname(d.vehicle_id), d.active ? 'Sí' : 'No',
        html`<div class="table-actions"><button class="secondary" data-action="toggle" data-id="${d.id}" data-active="${d.active}">${d.active ? 'Desactivar' : 'Activar'}</button><button class="danger-button" data-action="remove" data-id="${d.id}">Eliminar</button></div>`]),
      { empty: 'Aún no registras conductores.' })}`;
  }

  async submit_create() {
    await this.api.post('/transport/drivers', { name: this.value('#dName'), license: this.value('#dLicense'), vehicle_id: this.value('#dVehicle') || undefined });
    this.ctx.toast.success('Conductor guardado.'); await this.reload();
  }

  async on_toggle(el) { await this.api.put(`/transport/drivers/${el.dataset.id}`, { active: el.dataset.active !== 'true' }); await this.reload(); }

  async on_remove(el) { await this.api.delete(`/transport/drivers/${el.dataset.id}`); await this.reload(); }
}
