import { BaseView } from '../shared/BaseView.js';
import { html, option } from '../shared/dom.js';
import { CATEGORIES, PLANS } from '../shared/constants.js';
import { PLAN_LABEL } from '../shared/Formatter.js';
import { CURRENCIES } from '../shared/GeoService.js';
import { LocationFields } from '../shared/LocationFields.js';

/** Crear o editar un evento: cada dato invalido responde con su propio mensaje desde el servidor. */
export class EventFormView extends BaseView {
  get editing() { return !!this.params.id; }

  get title() { return this.editing ? 'Editar evento' : 'Crear evento'; }

  async load() {
    this.ev = this.editing ? (await this.api.get('/events/mine')).items.find((e) => e.id === this.params.id) : null;
    if (this.editing && !this.ev) throw new Error('Evento no encontrado en tu empresa.');
    const me = this.ctx.profile;
    this.loc = new LocationFields('e', this.ctx.geo, this.ev || { country: me.country, region: me.region, city: me.city, zone: me.zone }, { requireZone: true });
    this.imageKey = this.ev?.image_key || '';
  }

  localValue(iso) {
    if (!iso) return '';
    const d = new Date(iso); const p = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  }

  template() {
    const e = this.ev || {};
    return html`<a class="text-button" href="#/">← Mis eventos</a><form class="panel form" data-submit="save"><h1>${this.editing ? 'Editar evento' : 'Crear evento'}</h1>
      <div class="fields">
        <div class="field"><label for="eTitle">Nombre</label><input id="eTitle" value="${e.title || ''}" required></div>
        <div class="field"><label for="eCategory">Categoría</label><select id="eCategory">${CATEGORIES.map((c) => option(c, c, c === e.category))}</select></div>
        <div class="field"><label for="eDate">Fecha y hora</label><input id="eDate" type="datetime-local" value="${this.localValue(e.date)}" required></div>
        ${this.editing ? '' : this.loc.markup()}
        <div class="field"><label for="eLocation">Lugar</label><input id="eLocation" value="${e.location || ''}"></div>
        <div class="field"><label for="ePrice">Precio por persona</label><input id="ePrice" inputmode="decimal" value="${e.price ?? ''}" required></div>
        <div class="field"><label for="eCurrency">Moneda</label><select id="eCurrency"${this.editing ? ' disabled' : ''}>${CURRENCIES.map((c) => option(c, c, c === (e.currency || this.ctx.profile.base_currency || 'COP')))}</select></div>
        <div class="field"><label for="eCapacity">Cupo total</label><input id="eCapacity" type="number" min="1" value="${e.capacity ?? ''}" required></div>
      </div>
      <h3>Descuento por modalidad (0 a 100)</h3><div class="fields">${PLANS.map((p) => html`<div class="field"><label for="eDisc${p}">${PLAN_LABEL[p]} %</label><input id="eDisc${p}" type="number" min="0" max="100" step="1" value="${e.discounts?.[p] ?? { INDIVIDUAL: 0, PAREJA: 5, FAMILIAR: 10, ESCOLAR: 20 }[p]}"></div>`)}</div>
      <div class="field"><label for="eImage">Imagen (jpeg, png o webp)</label><input id="eImage" type="file" accept="image/jpeg,image/png,image/webp" data-change="image"><small class="muted" id="imageInfo">${this.imageKey ? 'Imagen cargada.' : 'Sin imagen.'}</small></div>
      <div class="field"><label for="eDesc">Descripción</label><textarea id="eDesc">${e.description || ''}</textarea></div>
      <button class="primary" id="saveEvent" type="submit">${this.editing ? 'Guardar cambios' : 'Guardar y publicar'}</button></form>`;
  }

  async afterPaint() { if (!this.editing) await this.loc.attach(this.root); }

  async change_image(input) {
    const file = input.files?.[0]; if (!file) return;
    const up = await this.api.post('/core/media/upload-url', { content_type: file.type, size: file.size });
    const form = new FormData(); Object.entries(up.fields).forEach(([k, v]) => form.append(k, v)); form.append('file', file);
    const res = await fetch(up.url, { method: 'POST', body: form });
    if (!res.ok) throw new Error('No se pudo subir la imagen.');
    this.imageKey = up.key; this.$('#imageInfo').textContent = 'Imagen cargada.';
  }

  async submit_save() {
    const discounts = Object.fromEntries(PLANS.map((p) => [p, this.value(`#eDisc${p}`)]));
    const date = this.fmt.toUtcIso(this.value('#eDate'));
    if (!date) throw new Error('Indica una fecha y hora válidas.');
    const body = { title: this.value('#eTitle'), category: this.value('#eCategory'), date, location: this.value('#eLocation'), price: this.value('#ePrice'),
      capacity: this.value('#eCapacity'), description: this.value('#eDesc'), discounts, image_key: this.imageKey || undefined };
    if (this.editing) {
      const ev = await this.api.put(`/events/${this.params.id}`, { ...body, capacity: Number(body.capacity) });
      this.ctx.toast.success('Evento actualizado.');
      this.ctx.router.navigate(`/events/${ev.id}/manage`);
      return;
    }
    const problem = this.loc.validate(); if (problem) throw new Error(problem);
    const v = this.loc.values();
    const ev = await this.api.post('/events', { ...body, capacity: Number(body.capacity), currency: this.value('#eCurrency'), country: v.country, region: v.region, city: v.city, zone: v.zone });
    this.ctx.toast.success('Evento creado y publicado.');
    this.ctx.router.navigate(`/events/${ev.id}/manage`);
  }
}
