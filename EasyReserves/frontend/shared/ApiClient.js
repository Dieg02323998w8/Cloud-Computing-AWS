export class ApiError extends Error {
  constructor(status, code, message, requestId) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export class ApiClient {
  constructor({ baseUrl = '', auth, fetchImpl } = {}) {
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.auth = auth;
    this.fetch = fetchImpl || ((...a) => globalThis.fetch(...a));
  }

  static query(params) {
    const entries = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== '');
    return entries.length ? '?' + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString() : '';
  }

  static async toError(res) {
    let body = null;
    try { body = await res.json(); } catch { /* cuerpo no JSON */ }
    const e = body?.error || {};
    const fallback = { 401: 'Tu sesión venció. Inicia sesión de nuevo.', 403: 'No tienes permiso para esta acción.', 404: 'No se encontró lo que buscas.', 429: 'Demasiadas solicitudes; espera un momento.' }[res.status] || 'Ocurrió un error inesperado.';
    return new ApiError(res.status, e.code || 'ERROR', e.message || fallback, e.request_id || res.headers?.get?.('x-request-id'));
  }

  async request(method, path, { body, query, headers = {}, raw = false, retry = true } = {}) {
    const h = { ...headers };
    const token = this.auth ? await this.auth.getToken() : null;
    if (token) h.Authorization = `Bearer ${token}`;
    if (body !== undefined) h['Content-Type'] = 'application/json';
    let res;
    try {
      res = await this.fetch(this.baseUrl + path + ApiClient.query(query), { method, headers: h, body: body !== undefined ? JSON.stringify(body) : undefined });
    } catch {
      throw new ApiError(0, 'NETWORK', 'No se pudo conectar con el servidor. Revisa tu conexión.');
    }
    if (res.status === 401 && token && retry) {
      if (await this.auth.refresh()) return this.request(method, path, { body, query, headers, raw, retry: false });
      this.auth.expire();
    }
    if (!res.ok) throw await ApiClient.toError(res);
    if (raw) return res;
    if (res.status === 204) return null;
    return res.json();
  }

  get(path, query) { return this.request('GET', path, { query }); }

  post(path, body = {}, headers) { return this.request('POST', path, { body, headers }); }

  put(path, body = {}) { return this.request('PUT', path, { body }); }

  patch(path, body = {}) { return this.request('PATCH', path, { body }); }

  delete(path, query) { return this.request('DELETE', path, { query }); }

  async blob(path, query) { return (await this.request('GET', path, { query, raw: true })).blob(); }

  /** Reserva: la clave de idempotencia permite reintentar sin duplicar. */
  book(path, body, key) { return this.post(path, body, { 'Idempotency-Key': key }); }
}

export const newIdempotencyKey = () => (globalThis.crypto?.randomUUID?.() || `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);
