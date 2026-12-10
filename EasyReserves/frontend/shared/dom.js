// Plantillas HTML con escape automatico: todo valor interpolado se escapa salvo que sea un fragmento de confianza (raw/html).
export class Safe {
  constructor(text) { this.text = text; }
  toString() { return this.text; }
}

export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const raw = (text) => new Safe(String(text ?? ''));

function fragment(value) {
  if (value instanceof Safe) return value.text;
  if (Array.isArray(value)) return value.map(fragment).join('');
  if (value === null || value === undefined || value === false) return '';
  return esc(value);
}

export function html(strings, ...values) {
  let out = '';
  strings.forEach((s, i) => { out += s; if (i < values.length) out += fragment(values[i]); });
  return new Safe(out);
}

export const attr = (name, on) => (on ? raw(` ${name}`) : raw(''));

export function table(headers, rows, { empty = 'Sin registros', className = '' } = {}) {
  if (!rows.length) return html`<div class="empty">${empty}</div>`;
  return html`<div class="tablewrap"><table class="${className}"><thead><tr>${headers.map((h) => html`<th>${h}</th>`)}</tr></thead>
    <tbody>${rows.map((r) => html`<tr>${r.map((c) => html`<td>${c}</td>`)}</tr>`)}</tbody></table></div>`;
}

export const field = (id, label, control) => html`<div class="field"><label for="${id}">${label}</label>${control}</div>`;
export const option = (value, label, selected) => html`<option value="${value}"${attr('selected', selected)}>${label}</option>`;
export const val = (root, selector) => (root.querySelector(selector)?.value ?? '').trim();
