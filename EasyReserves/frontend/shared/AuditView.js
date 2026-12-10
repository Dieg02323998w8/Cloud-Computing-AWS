import { BaseView } from './BaseView.js';
import { html, table } from './dom.js';

/** Historial: consolidado con filtros para el propietario; historial propio para los demas. */
export class AuditView extends BaseView {
  get title() { return 'Historial'; }

  get isOwner() { return this.ctx.profile?.role === 'COMPANY_OWNER'; }

  async load() {
    const f = this.filters || {};
    this.items = (this.isOwner ? await this.api.get('/core/audit', { action: f.action, actor_id: f.actor, since: f.since, until: f.until, order: f.order })
      : await this.api.get('/core/audit/me')).items;
  }

  template() {
    return html`<h1>${this.isOwner ? 'Historial de la empresa' : 'Mi historial'}</h1>
      ${this.isOwner ? html`<form class="inline-actions" data-submit="filter"><input id="hAction" placeholder="Acción (p. ej. EVENT_CREATED)"><input id="hActor" placeholder="Id de usuario">
        <input id="hSince" type="date" aria-label="Desde"><input id="hUntil" type="date" aria-label="Hasta">
        <select id="hOrder" aria-label="Orden"><option value="desc">Más recientes primero</option><option value="asc">Más antiguos primero</option></select>
        <button class="secondary" type="submit">Filtrar</button></form>` : ''}
      ${table(['Fecha', 'Acción', 'Usuario', 'Detalle'], this.items.map((i) => [this.fmt.dateTime(i.ts), i.action, i.actor_id, JSON.stringify(i.detail || {})]), { empty: 'Sin registros.' })}`;
  }

  async submit_filter() {
    const day = (v, end) => (v ? `${v}T${end ? '23:59:59' : '00:00:00'}` : undefined);
    this.filters = { action: this.value('#hAction') || undefined, actor: this.value('#hActor') || undefined, since: day(this.value('#hSince')), until: day(this.value('#hUntil'), true), order: this.value('#hOrder') };
    await this.reload();
  }
}
