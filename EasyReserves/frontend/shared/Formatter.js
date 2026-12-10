const ZERO_DECIMAL = new Set(['COP', 'JPY', 'KRW', 'CLP', 'PYG', 'VND', 'ISK', 'UGX']);

export const PLAN_LABEL = { INDIVIDUAL: 'Individual', PAREJA: 'Pareja', FAMILIAR: 'Familiar', ESCOLAR: 'Escolar' };
export const PLAN_RULE = { INDIVIDUAL: 'Desde 1 persona', PAREJA: 'Exactamente 2 personas', FAMILIAR: 'Desde 3 personas', ESCOLAR: 'Desde 20 personas' };
export const STATUS_LABEL = {
  CONFIRMED: 'Confirmada', WAITLIST: 'En lista de espera', CANCELLED: 'Cancelada', COMPLETED: 'Asistió',
  PENDING: 'Pendiente', ACCEPTED: 'Aceptada', REJECTED: 'Rechazada', PUBLISHED: 'Publicado', UNPUBLISHED: 'Despublicado', DRAFT: 'Borrador',
};
export const LEDGER_LABEL = {
  SALE: 'Venta', CANCELLATION: 'Cancelación (reverso)', SERVICE_INCOME: 'Ingreso por servicio', SERVICE_EXPENSE: 'Gasto por servicio',
  MANUAL_INCOME: 'Ingreso manual', MANUAL_EXPENSE: 'Gasto manual',
};
export const COMPANY_LABEL = { EVENTS: 'Eventos', LODGING: 'Hospedaje', TRANSPORT: 'Transporte', CLIENT: 'Cliente' };

export class Formatter {
  static money(amount, currency = 'COP') {
    if (amount === null || amount === undefined || amount === '') return '—';
    const digits = ZERO_DECIMAL.has(currency) ? 0 : 2;
    try {
      return new Intl.NumberFormat('es-CO', { style: 'currency', currency, minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Number(amount));
    } catch {
      return `${currency} ${amount}`;
    }
  }

  /** Equivalencia informativa: nunca se presenta como importe cobrado; sin tasa se avisa. */
  static equivalent(eq) {
    if (!eq) return '';
    if (!eq.available) return 'Conversión no disponible';
    return `≈ ${Formatter.money(eq.total, eq.currency)} (informativo)`;
  }

  static dateTime(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' });
  }

  static date(iso) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? '—' : d.toLocaleDateString('es-CO', { dateStyle: 'medium' });
  }

  static toUtcIso(localValue) {
    const d = new Date(localValue);
    if (!localValue || Number.isNaN(d.getTime())) return null;
    return d.toISOString().replace(/\.\d{3}Z$/, 'Z');
  }

  static stars(n) { return '★'.repeat(Math.round(n || 0)) + '☆'.repeat(5 - Math.round(n || 0)); }

  static plan(kind) { return PLAN_LABEL[kind] || kind; }

  static status(s) { return STATUS_LABEL[s] || s; }

  static initial(name) { return (name || '?').trim().charAt(0).toUpperCase(); }

  /** Descarga un Blob tal cual (conserva el BOM UTF-8 de los CSV). */
  static downloadBlob(filename, blob) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
