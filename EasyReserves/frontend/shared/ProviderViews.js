import { BaseView } from './BaseView.js';
import { html, table } from './dom.js';

const KIND = { lodging: 'LODGING', transport: 'TRANSPORT' };
const NAME = { lodging: 'hospedaje', transport: 'transporte' };

/** Panel de proveedor (hospedaje o transporte): solicitudes, vinculaciones y accesos. */
export class ProviderDashboardView extends BaseView {
  get service() { return this.props.service; }

  get title() { return 'Panel'; }

  async load() { this.d = await this.api.get(`/${this.service}/dashboard`); }

  template() {
    const d = this.d;
    const card = (label, v) => html`<div class="card"><small>${label}</small><div class="stat">${v}</div></div>`;
    return html`<h1>Panel de ${NAME[this.service]}</h1>
      <div class="grid metric-grid">${card('Solicitudes pendientes', d.requests.PENDING)}${card('Solicitudes aceptadas', d.requests.ACCEPTED)}${card('Vinculaciones pendientes', d.links.PENDING)}${card('Vinculaciones aceptadas', d.links.ACCEPTED)}</div>
      <div class="actions"><a class="primary link-as-button" href="#/links">Ver vinculaciones</a><a class="secondary link-as-button" href="#/requests">Ver solicitudes</a><a class="secondary link-as-button" href="#/ledger">Contabilidad</a></div>`;
  }
}

/** Bandeja de vinculaciones recibidas: solo el destinatario decide y la decision es definitiva. */
export class ProviderLinksView extends BaseView {
  get service() { return this.props.service; }

  get title() { return 'Vinculaciones'; }

  async load() { this.items = (await this.api.get(`/${this.service}/links`)).items; }

  template() {
    return html`<h1>Vinculaciones recibidas</h1><p class="muted">Solo las vinculaciones aceptadas hacen visibles tus servicios para los clientes de ese evento.</p>
      ${table(['Evento', 'Estado', 'Recibida', ''], this.items.map((l) => [l.event_title, this.fmt.status(l.status), this.fmt.dateTime(l.created_at),
        l.status === 'PENDING' ? html`<div class="table-actions"><button class="primary" data-action="accept" data-id="${l.id}">Aceptar</button><button class="danger-button" data-action="reject" data-id="${l.id}">Rechazar</button></div>` : this.fmt.status(l.status)]),
      { empty: 'No tienes solicitudes de vinculación.' })}`;
  }

  async decide(el, verb) {
    await this.api.post(`/${this.service}/links/${encodeURIComponent(el.dataset.id)}/${verb}`);
    this.ctx.toast.success(verb === 'accept' ? 'Vinculación aceptada.' : 'Vinculación rechazada.');
    await this.reload();
  }

  on_accept(el) { return this.decide(el, 'accept'); }

  on_reject(el) { return this.decide(el, 'reject'); }
}

/** Solicitudes de servicio de clientes: al aceptar se registran ingreso y gasto con la tasa congelada. */
export class ProviderRequestsView extends BaseView {
  get service() { return this.props.service; }

  get title() { return 'Solicitudes'; }

  async load() { this.items = (await this.api.get(`/${this.service}/requests`)).items; }

  template() {
    const lodging = KIND[this.service] === 'LODGING';
    return html`<h1>Solicitudes de ${NAME[this.service]}</h1>
      ${table(['Fecha', 'Servicio', lodging ? 'Noches / unidades' : 'Vehículos', 'Importe', 'Estado', ''], this.items.map((r) => [this.fmt.dateTime(r.created_at), r.item_name,
        lodging ? `${r.nights || 1} / ${r.units}` : r.units, this.fmt.money(r.amount, r.currency), this.fmt.status(r.status),
        r.status === 'PENDING' ? html`<div class="table-actions"><button class="primary" data-action="accept" data-id="${r.id}">Aceptar</button><button class="danger-button" data-action="reject" data-id="${r.id}">Rechazar</button></div>` : '']),
      { empty: 'No tienes solicitudes de servicio.' })}`;
  }

  async decide(el, verb) {
    await this.api.post(`/${this.service}/requests/${el.dataset.id}/${verb}`);
    this.ctx.toast.success(verb === 'accept' ? 'Solicitud aceptada: se registraron los asientos contables.' : 'Solicitud rechazada.');
    await this.reload();
  }

  on_accept(el) { return this.decide(el, 'accept'); }

  on_reject(el) { return this.decide(el, 'reject'); }
}
