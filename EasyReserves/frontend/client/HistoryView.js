import { BaseView } from '../shared/BaseView.js';
import { html, option } from '../shared/dom.js';
import { STATUS_LABEL } from '../shared/Formatter.js';

/** Historial: filtros por estado y texto, tiquetes, cancelacion, salida de la lista de espera y calificaciones. */
export class HistoryView extends BaseView {
  get title() { return 'Mi historial'; }

  async load() {
    this.f = this.f || { status: '', q: '' };
    this.items = (await this.api.get('/client/bookings', this.f)).items;
    this.services = (await this.api.get('/client/service-requests')).items;
    this.rating = null;
  }

  actions(b) {
    const out = [];
    out.push(html`<a class="secondary link-as-button" href="#/tickets/${b.id}">Tiquete</a>`);
    if (b.status === 'CONFIRMED') out.push(html`<button class="danger-button" data-action="cancel" data-id="${b.id}">Cancelar reserva</button>`);
    if (b.status === 'WAITLIST') out.push(html`<button class="danger-button" data-action="cancel" data-id="${b.id}">Salir de la cola</button>`);
    if (b.status === 'COMPLETED') out.push(html`<button class="secondary" data-action="rate" data-target="${b.event_id}" data-type="EVENT" data-name="${b.event_title}">Calificar evento</button>`);
    return out;
  }

  template() {
    return html`<div class="client-page-intro"><h1>Mi historial</h1></div>
      <form class="client-history-tools" data-submit="filter"><input id="hQ" type="search" placeholder="Buscar" value="${this.f.q}">
        <select id="hStatus" aria-label="Estado"><option value="">Todos</option>${['CONFIRMED', 'WAITLIST', 'COMPLETED', 'CANCELLED'].map((s) => option(s, STATUS_LABEL[s], this.f.status === s))}</select>
        <button class="secondary" type="submit">Filtrar</button></form>
      ${this.rating ? this.ratingForm() : ''}
      <div class="client-history-list" id="historyList">${this.items.length ? this.items.map((b) => html`<article class="client-history-card card" data-booking="${b.id}">
        <div class="history-date"><b>${new Date(b.event_date).getDate()}</b><span>${new Date(b.event_date).toLocaleDateString('es-CO', { month: 'short' })}</span></div>
        <div class="history-main"><span class="client-status status-${b.status.toLowerCase()}">${this.fmt.status(b.status)}</span><h3>${b.event_title}</h3>
          <p>${b.quantity} personas · ${this.fmt.plan(b.kind)} · <code>${b.ticket_code}</code></p>
          ${b.waitlist_position ? html`<p class="warn-chip info-chip">Posición en la cola: ${b.waitlist_position}</p>` : ''}</div>
        <div class="history-total"><b>${this.fmt.money(b.total, b.currency)}</b></div><div class="history-actions">${this.actions(b)}</div></article>`)
        : html`<div class="empty">No tienes reservas con esos filtros.</div>`}</div>
      <h2>Servicios de hospedaje y transporte</h2>
      ${this.services.length ? html`<div class="client-history-list">${this.services.map((s) => html`<div class="card" data-service="${s.id}"><span class="client-status status-${s.status.toLowerCase()}">${this.fmt.status(s.status)}</span>
        <b>${s.kind === 'LODGING' ? 'Hospedaje' : 'Transporte'}</b> · ${s.item_name} · ${this.fmt.money(s.client_amount, s.package_currency)}
        ${s.status === 'ACCEPTED' ? html`<button class="secondary" data-action="rate" data-target="${s.provider_company_id}" data-type="SERVICE" data-name="${s.item_name}">Calificar servicio</button>` : ''}</div>`)}</div>`
        : html`<div class="empty">Sin solicitudes de servicio.</div>`}`;
  }

  ratingForm() {
    const r = this.rating;
    return html`<form class="panel er-review-block" data-submit="review"><h3>Calificar: ${r.name}</h3>
      <div class="field"><label for="rStars">Calificación</label><select id="rStars">${[5, 4, 3, 2, 1].map((n) => option(n, '★'.repeat(n), n === 5))}</select></div>
      <div class="field"><label for="rComment">Comentario</label><textarea id="rComment" maxlength="500"></textarea></div>
      <div class="actions"><button class="primary" type="submit">Enviar reseña</button><button class="secondary" type="button" data-action="cancelRate">Cerrar</button></div></form>`;
  }

  async submit_filter() { this.f = { status: this.value('#hStatus'), q: this.value('#hQ') }; await this.reload(); }

  async on_cancel(el) {
    const waiting = el.textContent.includes('cola');
    await this.api.post(`/client/bookings/${el.dataset.id}/cancel`);
    this.ctx.toast.success(waiting ? 'Saliste de la lista de espera.' : 'Reserva cancelada. Se liberaron los cupos.');
    await this.reload();
  }

  on_rate(el) { this.rating = { id: el.dataset.target, type: el.dataset.type, name: el.dataset.name }; this.paint(); }

  on_cancelRate() { this.rating = null; this.paint(); }

  async submit_review() {
    const r = this.rating;
    await this.api.post('/core/reviews', { target_type: r.type, target_id: r.id, rating: Number(this.value('#rStars')), comment: this.value('#rComment') });
    this.ctx.toast.success('¡Gracias por tu reseña!');
    this.rating = null; this.paint();
  }
}
