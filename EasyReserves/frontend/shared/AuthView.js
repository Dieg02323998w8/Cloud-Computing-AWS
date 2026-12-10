import { BaseView } from './BaseView.js';
import { html, option, attr } from './dom.js';
import { LocationFields } from './LocationFields.js';
import { CURRENCIES, CURRENCY_BY_COUNTRY } from './GeoService.js';

/** Ingreso, registro (Cognito SignUp + codigo + POST /core/accounts), recuperacion y perfil pendiente. */
export class AuthView extends BaseView {
  constructor(ctx, props) {
    super(ctx, props);
    this.state = ['register', 'profile'].includes(props.query?.tab) ? props.query.tab : 'login';
    this.role = 'CLIENT';
    this.pending = null; // datos del registro en memoria entre pasos
    this.hint = '';
    this.loc = null;
  }

  get title() { return 'Ingresar'; }

  async load() {
    if (this.ctx.auth.isAuthenticated() && this.ctx.profile) this.ctx.goHome();
  }

  tabs() {
    return html`<div class="auth-tabs" role="tablist">
      <button type="button" id="tabLogin" data-action="tab" data-tab="login" class="${this.state === 'login' ? 'active' : ''}">Ingresar</button>
      <button type="button" id="tabRegister" data-action="tab" data-tab="register" class="${this.state === 'register' ? 'active' : ''}">Registrarme</button></div>`;
  }

  template() {
    const body = { login: () => this.loginForm(), register: () => this.registerForm(), confirm: () => this.confirmForm(),
      forgot: () => this.forgotForm(), reset: () => this.resetForm(), profile: () => this.profileForm() }[this.state]();
    const showTabs = ['login', 'register'].includes(this.state);
    return html`<section class="panel auth-card">${showTabs ? this.tabs() : ''}${body}</section>`;
  }

  // ---- formularios -------------------------------------------------------------------
  loginForm() {
    return html`<h1>Bienvenido</h1><form data-submit="login"><div class="fields">
      <div class="field"><label for="lEmail">Correo electrónico</label><input id="lEmail" type="email" autocomplete="username" required></div>
      <div class="field"><label for="lPass">Contraseña</label><input id="lPass" type="password" autocomplete="current-password" required></div></div>
      <div class="actions"><button class="primary" id="loginBtn" type="submit">Ingresar</button>
      <button class="link-button" type="button" data-action="tab" data-tab="forgot">¿Olvidaste tu contraseña?</button>
      <button class="link-button" type="button" data-action="tab" data-tab="confirm">Tengo un código de verificación</button></div></form>`;
  }

  registerForm() {
    const company = this.role === 'COMPANY_OWNER';
    return html`<h1>Crear cuenta</h1><form data-submit="register">
      <div class="field"><label for="regRole">Quiero registrarme como</label>
        <select id="regRole" data-change="role"><option value="CLIENT"${attr('selected', !company)}>Cliente</option>
        <option value="COMPANY_OWNER"${attr('selected', company)}>Empresa</option></select></div>
      <div class="fields">
        <div class="field"><label for="rName">${company ? 'Razón social' : 'Nombre completo'}</label><input id="rName" autocomplete="name" required minlength="2"></div>
        ${this.state === 'profile' ? '' : html`
        <div class="field"><label for="rEmail">Correo electrónico</label><input id="rEmail" type="email" autocomplete="email" required></div>
        <div class="field"><label for="rPass">Contraseña (mínimo 10 caracteres)</label><input id="rPass" type="password" autocomplete="new-password" required minlength="10"></div>`}
        <div class="field"><label for="rPhone">Teléfono (privado)</label><input id="rPhone" type="tel"></div>
        ${this.locationMarkup()}
        <div class="field"><label for="rAddress">Dirección ${company ? 'de la sede principal' : '(opcional, privada)'}</label><input id="rAddress"></div>
        ${company ? html`
          <div class="field"><label for="rCompanyType">Tipo de empresa</label><select id="rCompanyType">
            <option value="EVENTS">Eventos</option><option value="LODGING">Hospedaje</option><option value="TRANSPORT">Transporte</option></select></div>
          <div class="field"><label for="rOwnerName">Nombre del propietario</label><input id="rOwnerName" required></div>
          <div class="field"><label for="rTaxId">NIT</label><input id="rTaxId" required></div>` : ''}
        <div class="field"><label for="rCurrency">Moneda base</label><select id="rCurrency">${CURRENCIES.map((c) => option(c, c, c === 'COP'))}</select>
          <small class="muted">Se sugiere según el país; puedes cambiarla.</small></div>
      </div>
      <p class="muted">Te enviaremos un código a tu correo. Además recibirás un enlace de AWS para confirmar los avisos de reservas.</p>
      <div class="actions"><button class="primary" id="registerBtn" type="submit">Crear cuenta</button></div></form>`;
  }

  locationMarkup() {
    this.loc = new LocationFields('r', this.ctx.geo, { country: 'Colombia' }, { requireZone: this.role === 'COMPANY_OWNER' });
    return this.loc.markup();
  }

  confirmForm() {
    return html`<h1>Confirma tu correo</h1>
      ${this.hint ? html`<div class="banner" id="localHint">${this.hint}</div>` : ''}
      <form data-submit="confirm"><div class="fields">
      <div class="field"><label for="cEmail">Correo</label><input id="cEmail" type="email" value="${this.pending?.email || ''}" required></div>
      <div class="field"><label for="cCode">Código de verificación</label><input id="cCode" inputmode="numeric" autocomplete="one-time-code" required></div></div>
      ${this.pending ? '' : html`<div class="field"><label for="cPass">Contraseña (para ingresar)</label><input id="cPass" type="password" autocomplete="current-password" required></div>`}
      <div class="actions"><button class="primary" type="submit">Confirmar</button>
      <button class="link-button" type="button" data-action="resend">Reenviar código</button></div></form>`;
  }

  forgotForm() {
    return html`<h1>Recuperar contraseña</h1><form data-submit="forgot"><div class="field"><label for="fEmail">Correo electrónico</label><input id="fEmail" type="email" required></div>
      <div class="actions"><button class="primary" type="submit">Enviar código</button><button class="link-button" type="button" data-action="tab" data-tab="login">Volver</button></div></form>`;
  }

  resetForm() {
    return html`<h1>Nueva contraseña</h1>${this.hint ? html`<div class="banner">${this.hint}</div>` : ''}
      <form data-submit="reset"><div class="fields">
      <div class="field"><label for="xEmail">Correo</label><input id="xEmail" type="email" value="${this.resetEmail || ''}" required></div>
      <div class="field"><label for="xCode">Código</label><input id="xCode" required></div>
      <div class="field"><label for="xPass">Nueva contraseña</label><input id="xPass" type="password" minlength="10" required></div></div>
      <div class="actions"><button class="primary" type="submit">Cambiar contraseña</button></div></form>`;
  }

  profileForm() {
    return html`<h1>Completa tu perfil</h1><p class="muted">Tu cuenta ya existe; falta indicar cómo vas a usar EasyReserves.</p>${this.registerForm()}`;
  }

  async afterPaint() {
    if (this.loc && this.$('#rCountry')) {
      await this.loc.attach(this.root);
      this.$('#rCountry').addEventListener('change', (e) => {
        const cur = CURRENCY_BY_COUNTRY[e.target.value];
        if (cur && this.$('#rCurrency')) this.$('#rCurrency').value = cur;
      });
    }
  }

  // ---- acciones ----------------------------------------------------------------------------
  async on_tab(el) { this.state = el.dataset.tab; this.hint = ''; this.paint(); await this.afterPaint(); }

  async change_role(el) { this.role = el.value; this.paint(); await this.afterPaint(); }

  profileBody() {
    const v = this.loc.values();
    const company = this.role === 'COMPANY_OWNER';
    const body = { role: this.role, name: this.value('#rName'), country: v.country, region: v.region, city: v.city, zone: v.zone || null,
      address: this.value('#rAddress') || null, phone: this.value('#rPhone') || null, base_currency: this.value('#rCurrency') || 'COP' };
    if (company) Object.assign(body, { company_type: this.value('#rCompanyType'), owner_name: this.value('#rOwnerName'), nit: this.value('#rTaxId') });
    return body;
  }

  async submit_register() {
    const problem = this.loc.validate();
    if (problem) throw new Error(problem);
    const email = this.value('#rEmail'); const password = this.$('#rPass')?.value || '';
    this.pending = { email, password, body: this.profileBody() };
    if (this.state === 'profile') { await this.finish(); return; }
    const r = await this.ctx.auth.signUp(email, password);
    this.hint = r.hint || '';
    this.state = 'confirm';
    this.paint();
  }

  async submit_confirm() {
    const email = this.value('#cEmail'); const code = this.value('#cCode');
    await this.ctx.auth.confirm(email, code);
    const password = this.pending?.password || this.$('#cPass')?.value;
    await this.ctx.auth.login(email, password);
    if (this.pending) { await this.finish(); return; }
    await this.afterLogin();
  }

  async on_resend() { await this.ctx.auth.resendCode(this.value('#cEmail')); this.ctx.toast.success('Código reenviado.'); }

  async finish() {
    const profile = await this.ctx.api.post('/core/accounts', this.pending.body);
    await this.ctx.auth.refresh(); // el nuevo token incluye el grupo del usuario
    this.pending = null;
    this.ctx.toast.success('Cuenta creada. Revisa tu correo para confirmar los avisos.');
    await this.ctx.onLoggedIn(profile);
  }

  async afterLogin() {
    try {
      await this.ctx.api.get('/core/accounts/me');
    } catch (err) {
      if (err.status === 404) { this.state = 'profile'; this.role = 'CLIENT'; this.paint(); await this.afterPaint(); return; }
      throw err;
    }
    await this.ctx.onLoggedIn();
  }

  async submit_login() {
    try {
      await this.ctx.auth.login(this.value('#lEmail'), this.$('#lPass').value);
    } catch (err) {
      if (/confirmar tu correo/.test(err.message)) { this.state = 'confirm'; this.paint(); }
      throw err;
    }
    await this.afterLogin();
  }

  async submit_forgot() {
    this.resetEmail = this.value('#fEmail');
    const r = await this.ctx.auth.forgotPassword(this.resetEmail);
    this.hint = r?.hint || '';
    this.state = 'reset'; this.paint();
  }

  async submit_reset() {
    await this.ctx.auth.resetPassword(this.value('#xEmail'), this.value('#xCode'), this.$('#xPass').value);
    this.ctx.toast.success('Contraseña actualizada. Ya puedes ingresar.');
    this.state = 'login'; this.paint();
  }
}
