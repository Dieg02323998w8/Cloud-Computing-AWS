import { BaseView } from '../shared/BaseView.js';
import { html } from '../shared/dom.js';
import { COMPANY_LABEL } from '../shared/Formatter.js';

const KINDS = [['', 'Todos'], ['CLIENT', 'Clientes'], ['EVENTS', 'Eventos'], ['LODGING', 'Hospedaje'], ['TRANSPORT', 'Transporte']];

function avatar(ctx, p) {
  return p.avatar_key ? html`<img class="avatar" alt="" src="${ctx.mediaUrl(p.avatar_key)}">` : html`<div class="avatar-placeholder">${ctx.fmt.initial(p.name)}</div>`;
}

/** Comunidad: perfiles publicos (nunca muestran correo, documento, telefono ni direccion). */
export class CommunityView extends BaseView {
  get title() { return 'Comunidad'; }

  get logged() { return !!this.ctx.profile; }

  async load() {
    this.f = this.f || { q: '', kind: '' };
    this.items = (await this.api.get('/core/profiles', this.f)).items;
    this.following = new Set(this.logged ? (await this.api.get('/core/follows')).items.map((p) => p.id) : []);
  }

  template() {
    return html`<div class="client-page-intro"><h1>Comunidad</h1><p>Descubre a quienes organizan y asisten.</p></div>
      <form class="client-community-tools" data-submit="search"><input id="cQ" type="search" placeholder="Buscar perfiles" value="${this.f.q}">
        <div class="pill-row" role="group">${KINDS.map(([v, l]) => html`<button type="button" data-action="kind" data-kind="${v}" class="${this.f.kind === v ? 'active' : ''}">${l}</button>`)}</div>
        <button class="secondary" type="submit">Buscar</button></form>
      <p class="client-community-count" id="communityCount">${this.items.length} perfiles</p>
      <div class="grid">${this.items.map((p) => html`<article class="card person-card" data-profile="${p.id}">${avatar(this.ctx, p)}<h3>${p.name}</h3>
        <span class="tag">${COMPANY_LABEL[p.kind] || p.kind}</span><p class="muted">${p.city || ''}</p>
        <div class="actions"><a class="secondary link-as-button" href="#/community/${p.id}">Ver perfil</a>
        ${this.ctx.profile?.role === 'CLIENT' && p.id !== this.ctx.profile.id ? html`<button class="primary" data-action="follow" data-id="${p.id}" data-on="${this.following.has(p.id)}">${this.following.has(p.id) ? 'Dejar de seguir' : 'Seguir'}</button>` : ''}</div></article>`)}</div>
      ${this.items.length ? '' : html`<div class="empty">No hay perfiles con esa búsqueda.</div>`}`;
  }

  async submit_search() { this.f = { ...this.f, q: this.value('#cQ') }; await this.reload(); }

  async on_kind(el) { this.f = { ...this.f, kind: el.dataset.kind, q: this.value('#cQ') }; await this.reload(); }

  async on_follow(el) {
    if (el.dataset.on === 'true') await this.api.delete(`/core/follows/${el.dataset.id}`); else await this.api.post(`/core/follows/${el.dataset.id}`);
    await this.reload();
  }
}

export class PublicProfileView extends BaseView {
  get title() { return 'Perfil'; }

  async load() {
    this.p = await this.api.get(`/core/profiles/${this.params.id}`);
    this.reviews = await this.api.get('/core/reviews', { target_id: this.params.id }).catch(() => null);
  }

  template() {
    const p = this.p;
    return html`<a class="text-button" href="#/community">← Comunidad</a>
      <section class="public-profile">${avatar(this.ctx, p)}<h1 id="profileName">${p.name}</h1><span class="tag">${COMPANY_LABEL[p.kind] || p.kind}</span>
      <p class="muted">${[p.city, p.country].filter(Boolean).join(', ')} · ${p.followers} seguidores</p>
      <p>${p.bio || 'Sin biografía.'}</p>
      ${p.rating?.count ? html`<p><span class="stars-static">${this.fmt.stars(p.rating.average)}</span> ${p.rating.average} (${p.rating.count})</p>` : ''}
      ${p.activity ? html`<div class="section"><h3>Actividad</h3>${p.activity.map((a) => html`<div class="card">${a.event} · ${this.fmt.dateTime(a.date)} · ${this.fmt.status(a.status)}</div>`)}</div>` : ''}
      ${this.reviews?.items?.length ? html`<div class="section"><h3>Reseñas</h3>${this.reviews.items.map((r) => html`<div class="card"><span class="stars-static">${this.fmt.stars(r.rating)}</span> ${r.comment}</div>`)}</div>` : ''}</section>`;
  }
}
