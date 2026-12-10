import { BaseView } from '../shared/BaseView.js';
import { html, table } from '../shared/dom.js';

export class DashboardView extends BaseView {
  get title() { return 'Panel'; }

  async load() {
    this.d = await this.api.get('/events/dashboard');
    this.events = (await this.api.get('/events/mine')).items;
  }

  template() {
    const d = this.d; const sales = Object.entries(d.sales);
    const card = (label, v, id) => html`<div class="card"><small>${label}</small><div class="stat" id="${id}">${v}</div></div>`;
    return html`<div class="section-heading"><h1>Panel de eventos</h1><div class="actions"><a class="primary link-as-button" id="newEvent" href="#/events/new">Crear evento</a>
      <button class="secondary" data-action="export">Exportar CSV</button></div></div>
      <div class="grid metric-grid">${card('Eventos publicados', d.events.published, 'stPublished')}${card('Cupos reservados / capacidad', `${d.events.reserved} / ${d.events.capacity}`, 'stSeats')}
        ${card('Asistentes (confirmados)', d.attendees, 'stAttendees')}${card('Cancelaciones', d.bookings.CANCELLED || 0, 'stCancelled')}${card('En lista de espera', d.bookings.WAITLIST || 0, 'stWait')}
        ${card('Ventas registradas', sales.length ? sales.map(([c, v]) => this.fmt.money(v, c)).join(' · ') : '—', 'stSales')}</div>
      <h2>Mis eventos</h2>
      ${table(['Evento', 'Fecha', 'Estado', 'Cupos', ''], this.events.map((e) => [e.title, this.fmt.dateTime(e.date), this.fmt.status(e.status), `${e.reserved}/${e.capacity}`,
        html`<a class="secondary link-as-button" href="#/events/${e.id}/manage">Gestionar</a>`]), { empty: 'Aún no creas eventos.' })}`;
  }

  async on_export() { this.fmt.downloadBlob('eventos.csv', await this.api.blob('/events/export')); }
}
