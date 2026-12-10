import { loadConfig } from './shared/config.js';
import { ApiClient } from './shared/ApiClient.js';
import { AuthService } from './shared/AuthService.js';
import { Router } from './shared/Router.js';
import { Toast } from './shared/Toast.js';
import { Formatter, COMPANY_LABEL } from './shared/Formatter.js';
import { GeoService } from './shared/GeoService.js';
import { html, esc } from './shared/dom.js';
import { AuthView } from './shared/AuthView.js';
import { ProfileView } from './shared/ProfileView.js';
import { LedgerView } from './shared/LedgerView.js';
import { AdminsView } from './shared/AdminsView.js';
import { AuditView } from './shared/AuditView.js';
import { PublicHome } from './shared/PublicHome.js';
import { EventsView } from './client/EventsView.js';
import { EventDetailView } from './client/EventDetailView.js';
import { CommunityView, PublicProfileView } from './client/CommunityView.js';

const MODULES = { CLIENT: 'client', EVENTS: 'events', LODGING: 'lodging', TRANSPORT: 'transport' };

/** Aplicacion: sesion, router y carga con import() solo del modulo del rol (cliente, eventos, hospedaje o transporte). */
export class App {
  constructor({ config = loadConfig(), fetchImpl, storage, doc = globalThis.document, win = globalThis, hashSource, loader } = {}) {
    this.doc = doc;
    this.loader = loader || ((name) => import(`./${name}/module.js`));
    this.config = config;
    this.auth = new AuthService(config, { storage, fetchImpl });
    this.api = new ApiClient({ baseUrl: config.apiUrl, auth: this.auth, fetchImpl });
    this.router = new Router([], { hashSource, win, onChange: (r) => this.onRoute(r) });
    this.toast = new Toast(doc.getElementById('toasts'));
    this.mod = null; this.view = null; this.profile = null;
    this.ctx = {
      config, auth: this.auth, api: this.api, router: this.router, toast: this.toast, fmt: Formatter,
      geo: new GeoService(fetchImpl), profile: null, nextPath: null,
      mediaUrl: (key) => `${config.mediaBase}/${key}`,
      goHome: () => this.goHome(), onLoggedIn: (p) => this.onLoggedIn(p), logout: () => this.logout(),
    };
    this.auth.onExpire = () => { this.setProfile(null); this.mod = null; this.rebuild(); this.router.navigate('/auth'); };
    this.outlet = doc.getElementById('app');
  }

  setProfile(p) { this.profile = p; this.ctx.profile = p; }

  get role() { return this.profile?.role; }

  async start() {
    this.bindNav();
    if (this.auth.isAuthenticated()) {
      try { this.setProfile(await this.api.get('/core/accounts/me')); await this.loadModule(); } catch (err) {
        if (err.status === 404) this.pendingProfile = true;
      }
    }
    this.rebuild();
    this.renderNav();
    this.router.start();
    if (this.pendingProfile) { this.pendingProfile = false; this.router.navigate('/auth', { tab: 'profile' }); }
    if (this.profile) this.refreshNotifications();
  }

  async loadModule() {
    const key = this.role === 'CLIENT' ? 'client' : MODULES[this.profile?.company_type];
    this.mod = key && ['COMPANY_OWNER', 'COMPANY_ADMIN', 'CLIENT'].includes(this.role) ? await this.loader(key) : null;
  }

  rebuild() {
    const auth = (r) => ({ ...r, auth: true });
    const company = (r) => ({ ...r, auth: true, company: true });
    const shared = [
      { path: '/auth', view: AuthView },
      auth({ path: '/profile', view: ProfileView }),
      company({ path: '/ledger', view: LedgerView }),
      { ...company({ path: '/admins', view: AdminsView }), owner: true },
      auth({ path: '/audit', view: AuditView }),
      { path: '/community', view: CommunityView }, { path: '/community/:id', view: PublicProfileView },
    ];
    const pub = [{ path: '/', view: PublicHome }, { path: '/events', view: EventsView }, { path: '/events/:id', view: EventDetailView }];
    const own = this.mod ? this.mod.routes().map((r) => ({ ...r, auth: true })) : [];
    this.router.setRoutes([...own, ...shared, ...pub]);
  }

  // ---- navegacion -----------------------------------------------------------------------------
  navLinks() {
    if (!this.profile) return [{ path: '/', label: 'Inicio' }, { path: '/events', label: 'Eventos' }, { path: '/community', label: 'Comunidad' }];
    return (this.mod?.nav || []).filter((n) => !n.ownerOnly || this.role === 'COMPANY_OWNER');
  }

  renderNav(current = Router.parse(this.router.hashSource()).path) {
    const nav = this.doc.getElementById('mainNav');
    if (!nav) return;
    const links = this.navLinks();
    const active = (p) => (p === '/' ? current === '/' : current === p || current.startsWith(`${p}/`));
    nav.innerHTML = String(html`${links.map((l) => html`<a class="nav-link ${active(l.path) ? 'active' : ''}" href="#${l.path}">${l.label}</a>`)}
      ${this.profile ? html`<span class="user-chip" id="userChip">${this.profile.name} · ${COMPANY_LABEL[this.profile.company_type || 'CLIENT']}</span><button class="nav-btn" id="logoutBtn" data-nav="logout">Salir</button>`
        : html`<a id="accountNav" class="primary link-as-button" href="#/auth">Ingresar / Registrarme</a>`}`);
  }

  bindNav() {
    this.doc.getElementById('mainNav')?.addEventListener('click', (e) => {
      if (e.target.closest('[data-nav="logout"]')) this.logout();
    });
    this.doc.getElementById('notifBanner')?.addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-notif]');
      if (!btn) return;
      try {
        if (btn.dataset.notif === 'resend') { await this.api.post('/core/notifications/resubscribe'); this.toast.success('Enviamos un nuevo enlace de confirmación.'); }
        await this.refreshNotifications();
      } catch (err) { this.toast.error(err.message); }
    });
  }

  async refreshNotifications() {
    const el = this.doc.getElementById('notifBanner');
    if (!el) return;
    try {
      const s = await this.api.get('/core/notifications/status');
      el.innerHTML = s.confirmed ? '' : `<div class="banner warn" id="notifWarning" role="status">Para recibir avisos de tus reservas, confirma el enlace que AWS envió a <b>${esc(s.email)}</b>.
        <button class="link-button" data-notif="resend">Reenviar enlace</button> <button class="link-button" data-notif="check">Ya lo confirmé</button></div>`;
    } catch { el.innerHTML = ''; }
  }

  goHome() { this.go(this.ctx.nextPath || this.mod?.home || '/'); this.ctx.nextPath = null; }

  go(path) {
    const target = Router.build(path);
    if (this.router.hashSource() === target) this.router.resolve(); else this.router.navigate(path);
  }

  async onLoggedIn(profile) {
    this.setProfile(profile || await this.api.get('/core/accounts/me'));
    await this.loadModule();
    this.rebuild();
    this.renderNav();
    this.refreshNotifications();
    if (!this.mod) { this.toast.error('Esta cuenta no tiene pantallas en la aplicación.'); this.go('/'); return; }
    this.goHome();
  }

  async logout() {
    await this.auth.logout();
    this.setProfile(null); this.mod = null;
    this.rebuild(); this.renderNav();
    const banner = this.doc.getElementById('notifBanner'); if (banner) banner.innerHTML = '';
    this.go('/');
  }

  // ---- rutas ------------------------------------------------------------------------------------------
  onRoute({ route, params, query, path }) {
    this.view?.unmount();
    this.view = null;
    this.renderNav(path);
    if (!route && !this.profile && path !== '/') { this.ctx.nextPath = path; this.router.navigate('/auth'); return; }  // ruta de un rol: primero ingresar
    if (!route) { this.outlet.innerHTML = String(html`<div class="empty" id="notFound">Página no encontrada. <a href="#/">Ir al inicio</a></div>`); return; }
    if (route.auth && !this.profile) { this.ctx.nextPath = path; this.router.navigate('/auth'); return; }
    if ((route.owner && this.role !== 'COMPANY_OWNER') || (route.company && !['COMPANY_OWNER', 'COMPANY_ADMIN'].includes(this.role))) {
      this.outlet.innerHTML = String(html`<div class="banner error" role="alert">No tienes permiso para ver esta sección.</div>`); return;
    }
    this.outlet.scrollTop = 0;
    this.view = new route.view(this.ctx, { params, query, path, ...(route.props || {}) });
    this.view.mount(this.outlet);
    this.doc.title = `${this.view.title || 'EasyReserves'} · EasyReserves`;
  }
}

if (globalThis.document && !globalThis.ER_NO_AUTOSTART && globalThis.document.getElementById('app')) {
  new App().start().catch((err) => {
    document.getElementById('app').textContent = err.message;
  });
}
