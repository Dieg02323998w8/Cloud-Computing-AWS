// Router por hash (#/ruta): funciona en hosting estatico sin reescrituras en el servidor.
export class Router {
  constructor(routes = [], { onChange, hashSource, win = globalThis } = {}) {
    this.win = win;
    this.setRoutes(routes);
    this.onChange = onChange;
    this.hashSource = hashSource || (() => this.win.location.hash);
    this.listener = () => this.resolve();
  }

  setRoutes(routes) {
    this.routes = routes.map((r) => ({ ...r, regex: Router.compile(r.path), keys: [...r.path.matchAll(/:(\w+)/g)].map((m) => m[1]) }));
  }

  static compile(path) {
    return new RegExp('^' + path.replace(/\/:\w+/g, '/([^/]+)') + '/?$');
  }

  static parse(hash) {
    const raw = (hash || '').replace(/^#/, '') || '/';
    const [path, qs = ''] = raw.split('?');
    return { path: path || '/', query: Object.fromEntries(new URLSearchParams(qs)) };
  }

  static build(path, query = {}) {
    const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== '' && v != null)).toString();
    return `#${path}${qs ? '?' + qs : ''}`;
  }

  match(path) {
    for (const r of this.routes) {
      const m = path.match(r.regex);
      if (m) return { route: r, params: Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])])) };
    }
    return null;
  }

  resolve() {
    const { path, query } = Router.parse(this.hashSource());
    const found = this.match(path);
    this.onChange?.(found ? { ...found, path, query } : { route: null, params: {}, path, query });
  }

  start() {
    this.win.addEventListener?.('hashchange', this.listener);
    this.resolve();
  }

  stop() { this.win.removeEventListener?.('hashchange', this.listener); }

  navigate(path, query) { this.win.location.hash = Router.build(path, query); }
}
