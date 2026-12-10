import { BaseView } from './BaseView.js';
import { html, table } from './dom.js';

/** Administradores de empresa: solo el propietario los crea y desactiva. */
export class AdminsView extends BaseView {
  get title() { return 'Administradores'; }

  async load() { this.items = (await this.api.get('/core/company/admins')).items; }

  template() {
    return html`<h1>Administradores de la empresa</h1>
      <p class="muted">Cada administrador usa su propio correo y contraseña, actúa sobre esta empresa y deja historial.</p>
      <form class="panel" data-submit="create"><div class="fields">
        <div class="field"><label for="aName">Nombre</label><input id="aName" required minlength="2"></div>
        <div class="field"><label for="aEmail">Correo</label><input id="aEmail" type="email" required></div>
        <div class="field"><label for="aPass">Contraseña (mínimo 10)</label><input id="aPass" type="password" minlength="10" required autocomplete="new-password"></div></div>
        <label class="privacy-toggle"><input id="aNotify" type="checkbox"> Recibe también los avisos de la empresa por correo</label>
        <button class="primary" type="submit">Crear administrador</button></form>
      ${table(['Nombre', 'Correo', 'Estado', ''], this.items.map((a) => [a.name, a.email, a.active ? 'Activo' : 'Desactivado',
        html`<button class="secondary" data-action="toggle" data-id="${a.id}" data-active="${a.active}">${a.active ? 'Desactivar' : 'Activar'}</button>`]), { empty: 'Aún no tienes administradores.' })}`;
  }

  async submit_create() {
    await this.api.post('/core/company/admins', { name: this.value('#aName'), email: this.value('#aEmail'), password: this.$('#aPass').value, subscribe_notifications: this.checked('#aNotify') });
    this.ctx.toast.success('Administrador creado.');
    await this.reload();
  }

  async on_toggle(el) {
    await this.api.patch(`/core/company/admins/${el.dataset.id}`, { active: el.dataset.active !== 'true' });
    await this.reload();
  }
}
