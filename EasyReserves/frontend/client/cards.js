import { html } from '../shared/dom.js';

export function eventCard(fmt, e, { favorite = null } = {}) {
  const lowStock = e.remaining > 0 && e.remaining <= 5;
  return html`<article class="card event-card" data-event="${e.id}">
    <div class="event-image">${e.image_key ? html`<img alt="" src="/medios/${e.image_key}">` : '🏞️'}</div>
    <div class="card-body"><span class="tag">${e.category}</span>
      <h3>${e.title}</h3><p class="muted">${e.city}${e.zone ? ` · ${e.zone}` : ''} · ${fmt.dateTime(e.date)}</p>
      <div class="card-meta"><b>${fmt.money(e.price, e.currency)}</b>
        <span class="${e.remaining === 0 ? 'warn-chip info-chip' : 'info-chip'}">${e.remaining === 0 ? 'Agotado' : lowStock ? `Quedan ${e.remaining}` : `${e.remaining} cupos`}</span></div>
      <div class="client-card-actions"><a class="primary link-as-button" href="#/events/${e.id}">Ver detalle</a>
        ${favorite === null ? '' : html`<button class="client-favorite ${favorite ? 'saved' : ''}" data-action="fav" data-id="${e.id}" aria-pressed="${favorite}" aria-label="Favorito">${favorite ? '♥ Guardado' : '♡ Guardar'}</button>`}</div>
    </div></article>`;
}
