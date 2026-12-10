import { BaseView } from '../shared/BaseView.js';
import { html } from '../shared/dom.js';

export class TicketView extends BaseView {
  get title() { return 'Tiquete'; }

  async load() { this.t = await this.api.get(`/client/bookings/${this.params.id}/ticket`); }

  template() {
    const t = this.t;
    return html`<a class="text-button" href="#/history">← Mi historial</a>
      <section class="panel ticket"><span class="muted">Código de confirmación</span><div><span class="ticket-code" id="ticketCode">${t.ticket_code}</span></div>
      <dl class="kv"><dt>Evento</dt><dd>${t.event}</dd><dt>Fecha</dt><dd>${this.fmt.dateTime(t.date)}</dd><dt>Lugar</dt><dd>${t.location || '—'}</dd>
        <dt>Empresa</dt><dd>${t.company}</dd><dt>Cliente</dt><dd>${t.customer}</dd><dt>Personas</dt><dd>${t.quantity} (${this.fmt.plan(t.kind)})</dd>
        <dt>Estado</dt><dd><span class="client-status status-${t.status.toLowerCase()}">${this.fmt.status(t.status)}</span></dd><dt>Total</dt><dd>${this.fmt.money(t.total, t.currency)}</dd></dl>
      <button class="secondary" data-action="print">Imprimir</button></section>`;
  }

  on_print() { globalThis.print(); }
}
