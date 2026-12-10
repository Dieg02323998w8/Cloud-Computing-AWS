import { BaseView } from '../shared/BaseView.js';
import { html, table } from '../shared/dom.js';

/** Gestion de un evento: reservas y asistentes (buscador sin tildes), asistencia, codigos y lista de espera. */
export class EventManageView extends BaseView {
  get title() { return 'Gestionar evento'; }

  async load() {
    const id = this.params.id;
    this.q = this.q || '';
    this.ev = (await this.api.get('/events/mine')).items.find((e) => e.id === id);
    if (!this.ev) throw new Error('Evento no encontrado en tu empresa.');
    this.res = await this.api.get(`/events/${id}/bookings`, { q: this.q });
    this.promos = (await this.api.get(`/events/${id}/promo-codes`)).items;
    this.wait = (await this.api.get(`/events/${id}/waitlist`)).items;
  }

  template() {
    const e = this.ev; const r = this.res;
    return html`<a class="text-button" href="#/">← Mis eventos</a>
      <div class="section-heading"><div><h1 id="eventName">${e.title}</h1><p class="muted">${this.fmt.dateTime(e.date)} · ${e.reserved}/${e.capacity} cupos · ${this.fmt.status(e.status)}</p></div>
        <div class="actions"><a class="secondary link-as-button" href="#/events/${e.id}/edit">Editar</a>
        ${e.status === 'PUBLISHED' ? html`<button class="danger-button" data-action="unpublish">Despublicar</button>` : ''}</div></div>
      <h2>Reservas y asistentes</h2>
      <form class="er-res-tools" data-submit="search"><div class="er-search"><input id="resQ" class="er-res-q" type="search" placeholder="Buscar por nombre, correo, cédula, código…" value="${this.q}"></div>
        <button class="secondary" type="submit">Buscar</button><span class="er-res-count" id="resCount">${r.count} de ${r.total}</span></form>
      ${table(['Cliente', 'Correo', 'Documento', 'Personas', 'Modalidad', 'Estado', 'Código', ''], r.items.map((b) => [b.customer_name, b.customer_email,
        b.document ? `${b.document.type} ${b.document.number}` : '—', b.quantity, this.fmt.plan(b.kind), this.fmt.status(b.status), html`<code>${b.ticket_code}</code>`,
        b.status === 'CONFIRMED' ? html`<button class="primary" data-action="attend" data-id="${b.id}">Marcar asistencia</button>` : '']), { empty: 'Sin reservas.' })}
      <h2>Lista de espera (${this.wait.length})</h2>
      ${table(['#', 'Cliente', 'Personas', 'Desde'], this.wait.map((w) => [w.position, w.customer_name, w.quantity, this.fmt.dateTime(w.created_at)]), { empty: 'Nadie en espera.' })}
      <h2>Códigos promocionales</h2>
      <form class="inline-actions" data-submit="promo"><input id="pCode" placeholder="Código (distingue mayúsculas)" required><input id="pPercent" type="number" min="0" max="100" placeholder="% adicional" value="10">
        <label class="privacy-toggle"><input id="pFree" type="checkbox"> Evento gratis</label><button class="primary" type="submit">Agregar</button></form>
      ${table(['Código', 'Descuento', 'Usos', ''], this.promos.map((p) => [html`<code>${p.code}</code>`, p.percent === 100 ? 'Gratis' : `${p.percent}%`, p.uses || 0,
        html`<button class="danger-button" data-action="delPromo" data-code="${p.code}">Eliminar</button>`]), { empty: 'Sin códigos.' })}`;
  }

  async submit_search() { this.q = this.value('#resQ'); await this.reload(); }

  async on_attend(el) { await this.api.post(`/events/${this.params.id}/bookings/${el.dataset.id}/attendance`); this.ctx.toast.success('Asistencia registrada: el cliente ya puede calificar.'); await this.reload(); }

  async on_unpublish() { await this.api.post(`/events/${this.params.id}/unpublish`); this.ctx.toast.success('Evento despublicado.'); await this.reload(); }

  async submit_promo() {
    await this.api.post(`/events/${this.params.id}/promo-codes`, { code: this.$('#pCode').value, percent: this.checked('#pFree') ? undefined : Number(this.value('#pPercent')), free: this.checked('#pFree') });
    this.ctx.toast.success('Código agregado.'); await this.reload();
  }

  async on_delPromo(el) { await this.api.delete(`/events/${this.params.id}/promo-codes`, { code: el.dataset.code }); await this.reload(); }
}
