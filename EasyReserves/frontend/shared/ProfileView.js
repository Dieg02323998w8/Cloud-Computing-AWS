import { BaseView } from './BaseView.js';
import { html, attr, option } from './dom.js';
import { LocationFields } from './LocationFields.js';
import { COMPANY_LABEL } from './Formatter.js';

const DOC_TYPES = [['CC', 'Cédula de ciudadanía'], ['CE', 'Cédula de extranjería'], ['TI', 'Tarjeta de identidad'], ['PASAPORTE', 'Pasaporte'], ['NIT', 'NIT'], ['OTRO', 'Otro']];

/** Perfil propio para cliente y empresas: datos, foto, privacidad, documento cifrado y estado de avisos. */
export class ProfileView extends BaseView {
  get title() { return 'Mi perfil'; }

  async load() {
    this.me = await this.api.get('/core/accounts/me');
    this.status = await this.api.get('/core/notifications/status').catch(() => null);
    this.avatarKey = this.me.avatar_key || '';
    this.loc = new LocationFields('p', this.ctx.geo, this.me, { requireZone: this.me.role === 'COMPANY_OWNER' });
  }

  notice() {
    const s = this.status;
    if (!s) return '';
    if (s.confirmed) return html`<div class="banner" id="notifOk">Avisos por correo activos en ${s.email}.</div>`;
    return html`<div class="banner warn" id="notifPending">Aún no confirmas los avisos: AWS envió un enlace a <b>${s.email}</b>. Sin esa confirmación no recibirás reservas ni solicitudes.
      <button class="link-button" data-action="resubscribe">Reenviar enlace</button></div>`;
  }

  template() {
    const m = this.me; const client = m.role === 'CLIENT'; const owner = m.role === 'COMPANY_OWNER';
    return html`<h1>Mi perfil</h1>${this.notice()}
      <form class="panel profile" data-submit="save">
        <div class="inline-actions"><span class="tag">${client ? 'Cliente' : `Empresa de ${COMPANY_LABEL[m.company_type] || ''}`}</span>
          ${m.role === 'COMPANY_ADMIN' ? html`<span class="tag">Administrador</span>` : ''}</div>
        <div class="client-profile-avatar" id="avatarBox">${this.avatarKey ? html`<img alt="Foto de perfil" src="${this.ctx.mediaUrl(this.avatarKey)}">` : html`<span>${this.fmt.initial(m.name)}</span>`}</div>
        <div class="field"><label for="pAvatar">Foto de perfil o logo (jpeg, png o webp, máx. 2 MB)</label>
          <input id="pAvatar" type="file" accept="image/jpeg,image/png,image/webp" data-change="avatar"></div>
        <div class="fields">
          <div class="field"><label for="pName">Nombre</label><input id="pName" value="${m.name}" required minlength="2"></div>
          ${m.role === 'COMPANY_ADMIN' ? '' : html`
          <div class="field"><label for="pEmail">Correo (privado)</label><input id="pEmail" type="email" value="${m.email}"><small class="muted">Si lo cambias, se crea una suscripción nueva y debes confirmarla.</small></div>
          <div class="field"><label for="pPhone">Teléfono (privado)</label><input id="pPhone" value="${m.phone || ''}"></div>
          <div class="field"><label for="pAddress">Dirección (privada)</label><input id="pAddress" value="${m.address || ''}"></div>
          ${this.loc.markup()}`}
        </div>
        <div class="field"><label for="pBio">Biografía pública</label><textarea id="pBio">${m.bio || ''}</textarea></div>
        ${client ? html`
          <label class="privacy-toggle"><input id="pShow" type="checkbox"${attr('checked', m.show_activity)}> Mostrar mi actividad en mi perfil público</label>
          <h3>Documento personal (opcional, cifrado)</h3>
          <p class="muted">Solo lo ve la empresa organizadora de un evento en el que tengas una reserva.</p>
          <div class="fields"><div class="field"><label for="pDocType">Tipo</label><select id="pDocType"><option value="">Sin documento</option>${DOC_TYPES.map(([v, l]) => option(v, l, m.document?.type === v))}</select></div>
          <div class="field"><label for="pDocNumber">Número</label><input id="pDocNumber" autocomplete="off" value="${m.document?.number || ''}"></div></div>` : ''}
        <div class="actions"><button class="primary" id="saveProfile" type="submit">Guardar perfil</button>
          ${owner || client ? html`<a class="secondary link-as-button" href="#/community/${m.id}">Ver mi perfil público</a>` : ''}</div>
        <p class="notice">Tu correo, teléfono, dirección y documento nunca aparecen en el perfil público.</p>
      </form>`;
  }

  async afterPaint() { if (this.me.role !== 'COMPANY_ADMIN') await this.loc.attach(this.root); }

  async change_avatar(input) {
    const file = input.files?.[0];
    if (!file) return;
    const up = await this.api.post('/core/media/upload-url', { content_type: file.type, size: file.size });
    const form = new FormData();
    Object.entries(up.fields).forEach(([k, v]) => form.append(k, v));
    form.append('file', file);
    const res = await fetch(up.url, { method: 'POST', body: form });
    if (!res.ok) throw new Error('No se pudo subir la imagen.');
    this.avatarKey = up.key;
    this.ctx.toast.success('Imagen subida. Guarda el perfil para aplicarla.');
    this.$('#avatarBox').innerHTML = String(html`<img alt="Vista previa" src="${this.ctx.mediaUrl(up.key)}">`);
  }

  async on_resubscribe() {
    this.status = await this.api.post('/core/notifications/resubscribe');
    this.ctx.toast.success('Enviamos un nuevo enlace de confirmación.');
    this.paint(); await this.afterPaint();
  }

  async submit_save() {
    const body = { name: this.value('#pName'), bio: this.value('#pBio'), avatar_key: this.avatarKey || undefined };
    if (this.me.role !== 'COMPANY_ADMIN') {
      const problem = this.loc.validate();
      if (problem) throw new Error(problem);
      const v = this.loc.values();
      Object.assign(body, { email: this.value('#pEmail'), phone: this.value('#pPhone') || undefined, address: this.value('#pAddress') || undefined, country: v.country, region: v.region, city: v.city, zone: v.zone || undefined });
    }
    if (this.me.role === 'CLIENT') {
      body.show_activity = this.checked('#pShow');
      if (this.value('#pDocType') && this.value('#pDocNumber')) Object.assign(body, { document_type: this.value('#pDocType'), document_number: this.value('#pDocNumber') });
    }
    this.me = await this.api.put('/core/accounts/me', body);
    this.ctx.profile = this.me;
    this.ctx.toast.success('Perfil actualizado.');
    this.status = await this.api.get('/core/notifications/status').catch(() => null);
    this.paint(); await this.afterPaint();
  }
}
