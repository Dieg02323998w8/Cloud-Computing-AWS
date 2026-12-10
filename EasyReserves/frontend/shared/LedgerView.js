import { BaseView } from './BaseView.js';
import { html, table, option } from './dom.js';
import { LEDGER_LABEL } from './Formatter.js';
import { CURRENCIES } from './GeoService.js';

/** Contabilidad: libro por fecha descendente, movimientos manuales y exportacion CSV (compartida por las tres empresas). */
export class LedgerView extends BaseView {
  get title() { return 'Contabilidad'; }

  async load() {
    const q = { since: this.filters?.since, until: this.filters?.until, type: this.filters?.type };
    this.data = await this.api.get('/core/ledger', q);
  }

  row(e) {
    const b = e.breakdown || {};
    const eq = e.conversion_available === false ? 'No disponible' : this.fmt.money(e.equivalent, e.base_currency);
    return [this.fmt.dateTime(e.ts), LEDGER_LABEL[e.type] || e.type, this.fmt.money(e.amount, e.currency), eq,
      e.currency === e.base_currency ? '—' : (e.rate ?? '—'), e.booking_id || '—', e.promo_code || '—',
      b.modality_pct != null ? `${b.modality_pct}% + ${b.promo_pct || 0}%` : '—', e.note || ''];
  }

  template() {
    const d = this.data; const s = d.summary;
    return html`<div class="section-heading"><h1>Contabilidad</h1><button class="secondary" id="exportLedger" data-action="export">Exportar CSV</button></div>
      <p class="muted">Reportes operativos en la moneda base (${d.base_currency}); no es contabilidad fiscal certificada.</p>
      <div class="grid"><div class="card"><small>Balance</small><div class="stat" id="ledgerBalance">${this.fmt.money(s.balance, d.base_currency)}</div></div>
        ${Object.entries(s.by_type).map(([t, v]) => html`<div class="card"><small>${LEDGER_LABEL[t] || t}</small><div class="stat">${this.fmt.money(v, d.base_currency)}</div></div>`)}
        ${s.unconverted_entries ? html`<div class="card"><small>Sin conversión disponible</small><div class="stat">${s.unconverted_entries}</div></div>` : ''}</div>
      <form class="panel" data-submit="manual"><h3>Movimiento manual</h3><div class="fields">
        <div class="field"><label for="mKind">Tipo</label><select id="mKind"><option value="INCOME">Ingreso</option><option value="EXPENSE">Gasto</option></select></div>
        <div class="field"><label for="mAmount">Importe</label><input id="mAmount" inputmode="decimal" required></div>
        <div class="field"><label for="mCurrency">Moneda</label><select id="mCurrency">${CURRENCIES.map((c) => option(c, c, c === d.base_currency))}</select></div>
        <div class="field"><label for="mNote">Nota</label><input id="mNote" maxlength="200"></div></div>
        <button class="primary" type="submit">Registrar</button></form>
      <form class="inline-actions" data-submit="filter"><input id="fSince" type="date" aria-label="Desde"><input id="fUntil" type="date" aria-label="Hasta">
        <select id="fType" aria-label="Tipo"><option value="">Todos</option>${Object.entries(LEDGER_LABEL).map(([v, l]) => option(v, l, this.filters?.type === v))}</select>
        <button class="secondary" type="submit">Filtrar</button></form>
      <h3>Movimientos (${d.entries.length})</h3>
      ${table(['Fecha', 'Tipo', 'Importe original', 'Equivalencia', 'Tasa', 'Reserva', 'Código', 'Descuentos', 'Nota'], d.entries.map((e) => this.row(e)), { empty: 'Aún no hay movimientos.' })}
      <p class="fx-note">Cada asiento conserva su moneda original y la tasa vigente al registrarlo; las correcciones son asientos de reverso.</p>`;
  }

  async submit_manual() {
    await this.api.post('/core/ledger', { kind: this.value('#mKind'), amount: this.value('#mAmount'), currency: this.value('#mCurrency'), note: this.value('#mNote') });
    this.ctx.toast.success('Movimiento registrado.');
    await this.reload();
  }

  async submit_filter() {
    const day = (v, end) => (v ? `${v}T${end ? '23:59:59' : '00:00:00'}` : undefined);
    this.filters = { since: day(this.value('#fSince')), until: day(this.value('#fUntil'), true), type: this.value('#fType') || undefined };
    await this.reload();
  }

  async on_export() {
    const blob = await this.api.blob('/core/ledger/export');
    this.fmt.downloadBlob('libro-contable.csv', blob);
  }
}
