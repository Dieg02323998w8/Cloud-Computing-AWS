import { html } from './dom.js';

/** Componente base: ciclo de vida, delegacion de eventos por data-action (sin handlers en linea, por la CSP). */
export class Component {
  constructor(ctx, props = {}) {
    this.ctx = ctx; this.props = props; this.params = props.params || {}; this.query = props.query || {};
    this.root = null; this.abort = null;
  }

  get api() { return this.ctx.api; }

  get fmt() { return this.ctx.fmt; }

  async mount(root) {
    this.root = root;
    const AC = root.ownerDocument?.defaultView?.AbortController || globalThis.AbortController;
    this.abort = new AC();
    this.bind();
    this.setHtml(html`<div class="loading"><span class="spinner"></span>Cargando…</div>`);
    try {
      await this.load();
      this.paint();
      await this.afterPaint?.();
    } catch (err) {
      this.showError(err);
    }
  }

  unmount() { this.abort?.abort(); this.root = null; }

  async load() {}

  paint() { this.setHtml(this.template()); }

  template() { return html``; }

  setHtml(safe) { if (this.root) this.root.innerHTML = String(safe); }

  showError(err) {
    if (err?.status === 401) return;
    this.setHtml(html`<div class="banner error" role="alert">${err?.message || 'Error inesperado'}</div>`);
  }

  async guard(fn, { success } = {}) {
    try {
      const r = await fn();
      if (success) this.ctx.toast.success(success);
      return r;
    } catch (err) {
      this.ctx.toast.error(err?.message || 'Error inesperado');
      return undefined;
    }
  }

  async reload() {
    await this.load();
    this.paint();
    await this.afterPaint?.();
  }

  bind() {
    const opts = { signal: this.abort.signal };
    const run = (prefix, e, attrName) => {
      const target = e.target.closest(`[${attrName}]`);
      if (!target || !this.root.contains(target)) return;
      const fn = this[`${prefix}_${target.getAttribute(attrName)}`];
      if (typeof fn !== 'function') return;
      if (e.type === 'click' || e.type === 'submit') e.preventDefault();
      this.guard(() => fn.call(this, target, e));
    };
    this.root.addEventListener('click', (e) => run('on', e, 'data-action'), opts);
    this.root.addEventListener('submit', (e) => run('submit', e, 'data-submit'), opts);
    this.root.addEventListener('change', (e) => run('change', e, 'data-change'), opts);
    this.root.addEventListener('input', (e) => run('input', e, 'data-input'), opts);
  }

  // utilidades de formulario
  $(selector) { return this.root?.querySelector(selector); }

  value(selector) { return (this.$(selector)?.value ?? '').trim(); }

  checked(selector) { return !!this.$(selector)?.checked; }
}

export class BaseView extends Component {
  get title() { return ''; }
}
