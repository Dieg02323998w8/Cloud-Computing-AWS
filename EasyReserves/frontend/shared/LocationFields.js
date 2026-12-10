import { esc, html } from './dom.js';
import { COUNTRY_FALLBACK } from './GeoService.js';

/** Pais -> division -> ciudad (con sugerencias) -> zona. Sin conexion se escribe a mano. */
export class LocationFields {
  constructor(prefix, geo, defaults = {}, { requireZone = false } = {}) {
    this.p = prefix; this.geo = geo; this.defaults = defaults; this.requireZone = requireZone;
    this.manual = false;
  }

  markup() {
    const p = this.p;
    return html`
      <div class="field"><label for="${p}Country">País</label>
        <select id="${p}Country"><option value="">Cargando países…</option></select>
        <input id="${p}CountryText" placeholder="Escribe el país" value="${this.defaults.country || ''}" hidden></div>
      <div class="field"><label for="${p}Region">Departamento / estado / provincia</label>
        <select id="${p}Region" disabled><option value="">Primero elige un país</option></select>
        <input id="${p}RegionText" placeholder="Escribe la división administrativa" value="${this.defaults.region || ''}" hidden></div>
      <div class="field"><label for="${p}City">Ciudad / municipio</label>
        <input id="${p}City" list="${p}Cities" autocomplete="off" value="${this.defaults.city || ''}" placeholder="Selecciona o escribe">
        <datalist id="${p}Cities"></datalist></div>
      <div class="field"><label for="${p}Zone">Zona / barrio / sector${this.requireZone ? ' (obligatorio)' : ''}</label>
        <input id="${p}Zone" value="${this.defaults.zone || ''}" placeholder="Barrio, sector o zona"></div>`;
  }

  async attach(root) {
    const q = (s) => root.querySelector(`#${this.p}${s}`);
    this.el = { country: q('Country'), countryText: q('CountryText'), region: q('Region'), regionText: q('RegionText'), city: q('City'), cities: q('Cities'), zone: q('Zone') };
    const { country, region } = this.el;
    country.addEventListener('change', () => this.loadRegions(country.value));
    region.addEventListener('change', () => this.loadCities());
    let list;
    try { list = (await this.geo.countries()).map((c) => ({ code: c.code, name: c.name })).sort((a, b) => a.name.localeCompare(b.name, 'es')); } catch { list = null; }
    if (!this.el.country.isConnected) return;
    if (!list || !list.length) { this.useManual(); return; }
    country.innerHTML = `<option value="">Selecciona un país</option>` + list.map((c) => `<option value="${esc(c.code)}">${esc(c.name)}</option>`).join('') + '<option value="__custom">Otro (escribir)</option>';
    const wanted = list.find((c) => c.name.toLowerCase() === String(this.defaults.country || 'Colombia').toLowerCase());
    if (wanted) { country.value = wanted.code; await this.loadRegions(wanted.code); }
  }

  useManual() {
    this.manual = true;
    const { country, countryText, region, regionText } = this.el;
    country.hidden = true; region.hidden = true; countryText.hidden = false; regionText.hidden = false;
    if (!countryText.value) countryText.value = this.defaults.country || 'Colombia';
  }

  async loadRegions(cc) {
    const { region, regionText, country, countryText, cities } = this.el;
    cities.innerHTML = '';
    if (cc === '__custom') { countryText.hidden = false; region.hidden = true; regionText.hidden = false; return; }
    countryText.hidden = true; region.hidden = false; regionText.hidden = true;
    if (!cc) { region.disabled = true; return; }
    region.disabled = true; region.innerHTML = '<option value="">Cargando…</option>';
    try {
      const regions = await this.geo.regions(cc);
      region.innerHTML = '<option value="">Selecciona</option>' + regions.map((r) => `<option value="${esc(r.id)}">${esc(r.name)}</option>`).join('') + '<option value="__custom">No aparece (escribir)</option>';
      region.disabled = false;
      const wanted = regions.find((r) => r.name.toLowerCase() === String(this.defaults.region || '').toLowerCase());
      if (wanted) { region.value = wanted.id; await this.loadCities(); }
    } catch {
      region.hidden = true; regionText.hidden = false;
    }
    void country;
  }

  async loadCities() {
    const { region, regionText, country, cities } = this.el;
    if (region.value === '__custom') { regionText.hidden = false; return; }
    regionText.hidden = true;
    if (!region.value) return;
    try {
      const list = await this.geo.cities(country.value, region.value);
      cities.innerHTML = list.slice(0, 2000).map((c) => `<option value="${esc(c.name)}"></option>`).join('');
    } catch { cities.innerHTML = ''; }
  }

  values() {
    const e = this.el;
    const pick = (sel, text) => (sel.hidden || sel.value === '__custom' || sel.value === '' ? text.value.trim() : sel.selectedOptions[0].textContent.trim());
    return { country: pick(e.country, e.countryText), region: pick(e.region, e.regionText), city: e.city.value.trim(), zone: e.zone.value.trim(), countryCode: e.country.value && e.country.value !== '__custom' ? e.country.value : '' };
  }

  validate() {
    const v = this.values();
    if (!v.country || !v.region || !v.city) return 'Completa país, división administrativa y ciudad.';
    if (this.requireZone && !v.zone) return 'La zona es obligatoria para las empresas: así los proveedores de la misma ciudad y zona pueden encontrarse.';
    return null;
  }
}
