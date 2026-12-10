// Avisos no bloqueantes (sin dialogos del navegador para errores).
export class Toast {
  constructor(container) { this.container = container; }

  show(message, type = 'info', ms = 4500) {
    if (!this.container) return;
    const el = this.container.ownerDocument.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message; // textContent: nunca HTML
    this.container.appendChild(el);
    setTimeout(() => el.remove(), ms);
    return el;
  }

  error(message) { return this.show(message, 'error', 7000); }

  success(message) { return this.show(message, 'success'); }
}
