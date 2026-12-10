import { BaseView } from '../shared/BaseView.js';
import { html, option, attr } from '../shared/dom.js';
import { PLAN_LABEL, PLAN_RULE } from '../shared/Formatter.js';
import { MIN_BY_PLAN, PLANS } from '../shared/constants.js';
import { newIdempotencyKey } from '../shared/ApiClient.js';

/** Detalle del evento y reserva (flujos F2 y F3): cotizacion, codigo, lista de espera y paquete integral. */
export class EventDetailView extends BaseView {
  get title() { return this.event?.title || 'Evento'; }

  get isClient() { return this.ctx.profile?.role === 'CLIENT'; }

  async load() {
    this.event = await this.api.get(`/events/${this.params.id}`);
    this.opts = { lodging: [], transport: [] };
    this.reviews = await this.api.get('/core/reviews', { target_id: this.params.id }).catch(() => null);
    if (this.isClient) this.opts = await this.api.get(`/client/events/${this.params.id}/package-options`).catch(() => this.opts);
    this.quote = null; this.key = null; this.result = null;
  }

  selection() {
    const body = { event_id: this.event.id, quantity: Number(this.value('#bQty')), kind: this.value('#bKind') || 'INDIVIDUAL' };
    const promo = this.$('#bPromo')?.value || '';
    if (promo) body.promo_code = promo; // se envia tal cual: el codigo distingue mayusculas y simbolos
    const lodging = this.value('#iLodging'); const transport = this.value('#iTransport');
    if (lodging) body.lodging = { accommodation_id: lodging, nights: Number(this.value('#iNights')) || 1, units: Number(this.value('#iUnits')) || 1 };
    if (transport) body.transport = { vehicle_id: transport };
    return body;
  }

  isIntegral(body) { return !!(body.lodging || body.transport); }

  template() {
    const e = this.event; const r = this.reviews;
    return html`<a class="text-button" href="#/events">← Eventos</a>
      <div class="detail-layout"><div>
        <div class="event-image large">${e.image_key ? html`<img alt="" src="/medios/${e.image_key}">` : '🏞️'}</div>
        <span class="tag">${e.category}</span><h1 id="eventTitle">${e.title}</h1>
        <p class="muted">${e.company_name ? html`<a href="#/community/${e.company_id}">${e.company_name}</a> · ` : ''}${e.city}${e.zone ? ` · ${e.zone}` : ''} · ${this.fmt.dateTime(e.date)}</p>
        <p>${e.description}</p>
        <div class="mini-stats"><span><b>${this.fmt.money(e.price, e.currency)}</b><small>por persona</small></span><span><b id="remaining">${e.remaining}</b><small>cupos disponibles</small></span></div>
        <h3>Descuentos por modalidad</h3><div>${PLANS.map((p) => html`<span class="info-chip">${PLAN_LABEL[p]} ${e.discounts[p]}% · ${PLAN_RULE[p]}</span>`)}</div>
        ${r?.summary?.count ? html`<h3>Reseñas</h3><p><span class="stars-static">${this.fmt.stars(r.summary.average)}</span> ${r.summary.average} (${r.summary.count})</p>` : ''}
      </div><aside class="panel" id="bookingPanel">${this.bookingPanel()}</aside></div>`;
  }

  bookingPanel() {
    const e = this.event;
    if (!this.isClient) {
      return html`<h3>Reservar</h3><p class="muted">Inicia sesión como cliente para reservar este evento.</p>
        <a class="primary link-as-button" id="loginToBook" href="#/auth" data-action="login">Ingresar o registrarme</a>`;
    }
    const q = this.quote;
    return html`<h3>Reservar</h3>
      <div class="field"><label for="bKind">Modalidad</label><select id="bKind" data-change="kind">${PLANS.map((p) => option(p, `${PLAN_LABEL[p]} (${e.discounts[p]}%)`, false))}</select><small class="muted" id="planRule">${PLAN_RULE.INDIVIDUAL}</small></div>
      <div class="field"><label for="bQty">Cantidad de personas</label><input id="bQty" type="number" min="1" max="300" value="1" data-input="reset"></div>
      <div class="field"><label for="bPromo">Código promocional</label><div class="inline-actions"><input id="bPromo" autocomplete="off" data-input="reset"><button class="secondary" type="button" id="validatePromo" data-action="validate">Validar</button></div><small id="promoMsg" class="muted"></small></div>
      <details><summary>Documento (opcional, cifrado)</summary><div class="field"><label for="bDocType">Tipo</label><select id="bDocType"><option value="">Sin documento</option><option value="CC">Cédula</option><option value="CE">Cédula de extranjería</option><option value="TI">Tarjeta de identidad</option><option value="PASAPORTE">Pasaporte</option></select></div>
        <div class="field"><label for="bDocNum">Número</label><input id="bDocNum" autocomplete="off"></div></details>
      ${this.opts.lodging.length || this.opts.transport.length ? html`<h4>Paquete integral (opcional)</h4>
        ${this.opts.lodging.length ? html`<div class="field"><label for="iLodging">Hospedaje</label><select id="iLodging" data-change="reset"><option value="">Sin hospedaje</option>${this.opts.lodging.map((a) => html`<option value="${a.id}">${a.name} · ${this.fmt.money(a.rate, a.currency)}/noche · ${a.provider_name}</option>`)}</select></div>
          <div class="fields"><div class="field"><label for="iNights">Noches</label><input id="iNights" type="number" min="1" value="1" data-input="reset"></div><div class="field"><label for="iUnits">Unidades</label><input id="iUnits" type="number" min="1" value="1" data-input="reset"></div></div>` : ''}
        ${this.opts.transport.length ? html`<div class="field"><label for="iTransport">Transporte</label><select id="iTransport" data-change="reset"><option value="">Sin transporte</option>${this.opts.transport.map((v) => html`<option value="${v.id}">${v.type} (${v.capacity} pax) · ${this.fmt.money(v.rate, v.currency)} · ${v.provider_name}</option>`)}</select></div>` : ''}` : ''}
      <label class="privacy-toggle"><input id="bWait" type="checkbox"> Si no hay cupos, ponerme en lista de espera</label>
      <div id="quoteBox">${q ? this.quoteBox(q) : ''}</div>
      ${this.result ? html`<div class="banner ${this.result.status === 'WAITLIST' ? 'warn' : ''}" id="bookingResult" role="status">${this.result.message}</div>` : ''}
      <div class="actions"><button class="secondary" type="button" id="quoteBtn" data-action="quote">Cotizar</button>
        <button class="primary" type="button" id="reserveBtn" data-action="reserve"${attr('disabled', e.remaining === 0 && false)}>Reservar</button></div>`;
  }

  quoteBox(q) {
    const b = q.breakdown; const f = this.fmt; const cur = b.currency;
    const rows = [['Evento', f.money(b.event_base, cur)], [`Descuento modalidad + código (${b.event_discount_pct}%)`, `− ${f.money(b.event_discount, cur)}`]];
    if (Number(b.lodging_base)) rows.push(['Hospedaje', f.money(b.lodging_base, cur)], ['Descuento hospedaje', `− ${f.money(b.lodging_discount, cur)}`]);
    if (Number(b.transport_base)) rows.push(['Transporte', f.money(b.transport_base, cur)], ['Descuento transporte', `− ${f.money(b.transport_discount, cur)}`]);
    return html`<dl class="price-breakdown" id="quoteBreakdown">${rows.map(([k, v]) => html`<dt>${k}</dt><dd>${v}</dd>`)}<dt class="total">Total estimado</dt><dd class="total" id="quoteTotal">${f.money(b.total, cur)}</dd></dl>
      <p class="fx-note">${f.equivalent(q.equivalent)} · Estimación, no es un pago.</p>`;
  }

  // ---- interaccion ------------------------------------------------------------------------------
  change_kind(el) {
    const min = MIN_BY_PLAN[el.value];
    const qty = this.$('#bQty'); if (Number(qty.value) < min || el.value === 'PAREJA') qty.value = min;
    this.$('#planRule').textContent = PLAN_RULE[el.value];
    this.change_reset();
  }

  change_reset() { this.quote = null; this.key = null; this.result = null; const box = this.$('#quoteBox'); if (box) box.innerHTML = ''; const res = this.$('#bookingResult'); if (res) res.remove(); }

  input_reset() { this.change_reset(); }

  on_login() { this.ctx.nextPath = `/events/${this.params.id}`; }

  async on_validate() {
    const code = this.$('#bPromo').value;
    const msg = this.$('#promoMsg');
    if (!code) { msg.textContent = 'Escribe un código.'; return; }
    try {
      const r = await this.api.post('/client/promo/validate', { event_id: this.event.id, code, quantity: Number(this.value('#bQty')) || undefined, kind: this.value('#bKind') });
      msg.textContent = r.free ? 'Código válido: evento gratis (100%).' : `Código válido: ${r.percent}% adicional.`;
    } catch (err) { msg.textContent = err.message; }
  }

  async on_quote() {
    this.quote = await this.api.post('/client/bookings/quote', this.selection());
    this.$('#quoteBox').innerHTML = String(this.quoteBox(this.quote));
  }

  async on_reserve() {
    const body = this.selection();
    const doc = { document_type: this.value('#bDocType') || undefined, document_number: this.value('#bDocNum') || undefined };
    this.key = this.key || newIdempotencyKey(); // un reintento con la misma clave devuelve la misma reserva
    const integral = this.isIntegral(body);
    if (!integral) Object.assign(body, { waitlist: this.checked('#bWait') });
    Object.assign(body, doc);
    let booking;
    try {
      booking = await this.api.book(integral ? '/client/bookings/integral' : '/client/bookings', body, this.key);
    } catch (err) {
      if (err.code === 'CAPACITY_EXCEEDED') throw new Error('No hay cupos suficientes. Marca la opción de lista de espera para guardar tu lugar.');
      throw err;
    }
    this.key = null;
    if (booking.status === 'WAITLIST') {
      this.result = { status: 'WAITLIST', message: `Quedaste en lista de espera (posición ${booking.waitlist_position}). Te avisaremos por correo si se libera un cupo.` };
      this.paint(); return;
    }
    this.ctx.toast.success(`Reserva confirmada: ${booking.ticket_code}`);
    this.ctx.router.navigate(`/tickets/${booking.id}`);
  }
}
