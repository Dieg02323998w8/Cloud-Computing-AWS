// Catalogo geografico publico (placedb, CC0). Si no hay conexion, la captura manual sigue disponible.
export const COUNTRY_FALLBACK = [
  { code: 'CO', name: 'Colombia' }, { code: 'US', name: 'Estados Unidos' }, { code: 'MX', name: 'México' }, { code: 'ES', name: 'España' },
  { code: 'PE', name: 'Perú' }, { code: 'EC', name: 'Ecuador' }, { code: 'PA', name: 'Panamá' }, { code: 'AR', name: 'Argentina' }, { code: 'CL', name: 'Chile' },
];

export const CURRENCY_BY_COUNTRY = { CO: 'COP', US: 'USD', MX: 'MXN', ES: 'EUR', DE: 'EUR', FR: 'EUR', IT: 'EUR', PT: 'EUR', PE: 'PEN', EC: 'USD', PA: 'USD', AR: 'ARS', CL: 'CLP', BR: 'BRL', CA: 'CAD', GB: 'GBP' };
export const CURRENCIES = ['COP', 'USD', 'EUR', 'MXN', 'PEN', 'ARS', 'CLP', 'BRL', 'CAD', 'GBP'];

export class GeoService {
  constructor(fetchImpl, base = 'https://api.placedb.org/v1') {
    this.fetch = fetchImpl || ((...a) => globalThis.fetch(...a));
    this.base = base;
    this.cache = new Map();
  }

  async json(path) {
    if (!this.cache.has(path)) {
      this.cache.set(path, this.fetch(`${this.base}${path}`, { headers: { Accept: 'application/json' } }).then((r) => {
        if (!r.ok) throw new Error('catalogo no disponible');
        return r.json();
      }).catch((e) => { this.cache.delete(path); throw e; }));
    }
    return this.cache.get(path);
  }

  async countries() { return (await this.json('/countries.json')).countries || []; }

  async regions(cc) { return (await this.json(`/regions/${cc}.json`)).regions || []; }

  async cities(cc, regionId) { return (await this.json(`/cities/${cc}/${regionId}.json`)).settlements || []; }
}
