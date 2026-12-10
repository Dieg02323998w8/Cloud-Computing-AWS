import { BaseView } from '../shared/BaseView.js';
import { html, option, table } from '../shared/dom.js';

/** Buscar proveedores de la misma ciudad y zona del evento y solicitar vinculacion (una por evento y proveedor). */
export class ProvidersView extends BaseView {
  get title() { return 'Proveedores'; }

  async load() {
    this.events = (await this.api.get('/events/mine')).items.filter((e) => e.status === 'PUBLISHED');
    this.eventId = this.eventId || this.events[0]?.id || '';
    this.kind = this.kind || 'LODGING';
    this.providers = this.eventId ? (await this.api.get('/events/providers', { type: this.kind, event_id: this.eventId })).items : [];
    this.links = (await this.api.get('/events/links')).items;
  }

  template() {
    return html`<h1>Proveedores y vinculaciones</h1>
      <p class="muted">Solo aparecen proveedores de la misma ciudad y zona del evento. La decisión del proveedor es definitiva.</p>
      <div class="inline-actions"><select id="pvEvent" aria-label="Evento" data-change="event">${this.events.map((e) => option(e.id, `${e.title} (${e.city} · ${e.zone})`, e.id === this.eventId))}</select>
        <div class="pill-row"><button class="${this.kind === 'LODGING' ? 'active' : ''}" data-action="kind" data-kind="LODGING">Hospedaje</button><button class="${this.kind === 'TRANSPORT' ? 'active' : ''}" data-action="kind" data-kind="TRANSPORT">Transporte</button></div></div>
      ${this.events.length ? '' : html`<div class="banner warn">Crea un evento publicado para buscar proveedores.</div>`}
      ${table(['Proveedor', 'Ciudad / zona', 'Vinculación', ''], this.providers.map((p) => [p.name, `${p.city} · ${p.zone}`, p.link_status ? this.fmt.status(p.link_status) : '—',
        p.link_status ? '' : html`<button class="primary" data-action="link" data-id="${p.id}">Solicitar vinculación</button>`]), { empty: 'No hay proveedores en la misma ciudad y zona.' })}
      <h2>Mis solicitudes</h2>
      ${table(['Evento', 'Tipo', 'Estado', 'Enviada'], this.links.map((l) => [l.event_title, l.provider_type === 'LODGING' ? 'Hospedaje' : 'Transporte', this.fmt.status(l.status), this.fmt.dateTime(l.created_at)]), { empty: 'Aún no solicitas vinculaciones.' })}`;
  }

  async change_event(el) { this.eventId = el.value; await this.reload(); }

  async on_kind(el) { this.kind = el.dataset.kind; await this.reload(); }

  async on_link(el) { await this.api.post(`/events/${this.eventId}/links`, { provider_id: el.dataset.id }); this.ctx.toast.success('Solicitud enviada al proveedor.'); await this.reload(); }
}
