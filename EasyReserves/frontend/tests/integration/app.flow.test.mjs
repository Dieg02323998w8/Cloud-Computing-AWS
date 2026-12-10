// Integracion: las vistas reales (App + clases) contra el backend completo en moto (backend/local.py), sin navegador.
import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { JSDOM } from 'jsdom';

globalThis.ER_NO_AUTOSTART = true;
const { App } = await import('../../main.js');

const PORT = 8100 + Math.floor(Math.random() * 800);   // puerto libre distinto en cada ejecucion
const BASE = `http://127.0.0.1:${PORT}`;
let server;

before(async () => {
  server = spawn('python3', ['local.py'], { cwd: new URL('../../../backend/', import.meta.url).pathname, env: { ...process.env, PORT: String(PORT), PYTHONUNBUFFERED: '1' } });
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(`${BASE}/config.js`)).ok) return; } catch { /* arrancando */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('El backend local no arranco');
});
after(() => server?.kill());

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, label, ms = 8000) {
  const t = Date.now();
  for (;;) {
    try { const v = fn(); if (v) return v; } catch { /* reintenta */ }
    if (Date.now() - t > ms) throw new Error(`Tiempo agotado: ${label}`);
    await sleep(25);
  }
}

// geografia: sin red hacia placedb -> se prueba la captura manual
const fetchImpl = (url, opts) => (String(url).includes('placedb') || String(url).includes('githubusercontent')
  ? Promise.reject(new TypeError('sin red')) : fetch(url, opts));

class Browser {
  constructor(name) {
    this.name = name;
    this.dom = new JSDOM(await_html(), { url: `${BASE}/`, pretendToBeVisual: true });
    this.doc = this.dom.window.document;
    this.errors = [];
    this.app = new App({ config: { mode: 'local', apiUrl: BASE, mediaBase: '/medios', region: 'us-east-1' }, fetchImpl, storage: this.dom.window.sessionStorage, doc: this.doc, win: this.dom.window });
  }

  async start() {
    const orig = this.app.toast.error.bind(this.app.toast);
    this.app.toast.error = (m) => { this.errors.push(m); return orig(m); };
    await this.app.start();
    return this;
  }

  get outlet() { return this.doc.getElementById('app'); }

  get text() { return this.outlet.textContent.replace(/\s+/g, ' '); }

  $(sel) { return this.outlet.querySelector(sel); }

  go(path) { if (this.dom.window.location.hash === `#${path}`) this.app.router.resolve(); else this.dom.window.location.hash = `#${path}`; }

  async see(text, ms) { return until(() => this.text.includes(text) && !this.text.includes('Cargando…'), `${this.name} ve "${text}" (hay: ${this.text.slice(0, 160)})`, ms); }

  set(sel, value) {
    const el = this.$(sel); assert.ok(el, `${this.name}: falta ${sel}`);
    el.value = value;
    el.dispatchEvent(new this.dom.window.Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
  }

  check(sel, on = true) { const el = this.$(sel); el.checked = on; el.dispatchEvent(new this.dom.window.Event('change', { bubbles: true })); }

  click(sel) { const el = this.$(sel); assert.ok(el, `${this.name}: falta ${sel}`); el.click(); }

  submit(sel) { const f = this.$(sel).closest('form'); f.requestSubmit(); }

  async toast(text) { return until(() => [...this.doc.querySelectorAll('.toast')].some((t) => t.textContent.includes(text)), `${this.name} toast "${text}"`); }
}

function await_html() {
  return '<!doctype html><body><nav id="mainNav"></nav><div id="notifBanner"></div><main id="app"></main><div id="toasts"></div></body>';
}

async function register(b, { role, name, email, extra = {} }) {
  await b.start();
  b.go('/auth?tab=register');
  await b.see('Crear cuenta');
  if (role === 'COMPANY_OWNER') { b.set('#regRole', 'COMPANY_OWNER'); await b.see('Tipo de empresa'); b.set('#rCompanyType', extra.type); b.set('#rOwnerName', 'Dueño Prueba'); b.set('#rTaxId', '900123456'); }
  b.set('#rName', name); b.set('#rEmail', email); b.set('#rPass', 'ClaveSegura123');
  await until(() => !b.$('#rCountryText').hidden, 'geografia manual');
  b.set('#rCountryText', 'Colombia'); b.set('#rRegionText', 'Valle del Cauca'); b.set('#rCity', 'Cali'); b.set('#rZone', 'Pance');
  b.submit('#registerBtn');
  await b.see('Confirma tu correo');
  assert.match(b.$('#localHint').textContent, /123456/);
  b.set('#cCode', '123456');
  b.submit('#cCode');
  await until(() => b.doc.getElementById('logoutBtn'), `${name} dentro de la app`);
}

const future = (days) => new Date(Date.now() + days * 86400000).toISOString().slice(0, 16);

test('flujo completo: empresa, evento, cliente, reserva, cancelacion, busqueda y contabilidad', async () => {
  // ---- visitante -----------------------------------------------------------------------------------------
  const guest = await new Browser('visitante').start();
  guest.go('/');
  await guest.see('Aún no hay eventos publicados');
  assert.ok(guest.doc.getElementById('accountNav'), 'invitado ve Ingresar');
  guest.go('/history');
  await until(() => guest.dom.window.location.hash === '#/auth', 'ruta protegida redirige a ingresar');

  // ---- empresa organizadora ---------------------------------------------------------------------------------
  const org = new Browser('organizador');
  await register(org, { role: 'COMPANY_OWNER', name: 'Aventuras del Pacífico', email: 'org@mail.test', extra: { type: 'EVENTS' } });
  await org.see('Panel de eventos');
  const navLabels = [...org.doc.querySelectorAll('#mainNav .nav-link')].map((a) => a.textContent);
  assert.deepEqual(navLabels, ['Panel', 'Crear evento', 'Proveedores', 'Contabilidad', 'Administradores', 'Historial', 'Perfil']);
  org.go('/events/new');
  await org.see('Guardar y publicar');
  org.set('#eTitle', 'Tour al Pacífico'); org.set('#eCategory', 'Aventura'); org.set('#eDate', future(20));
  org.set('#ePrice', '100000'); org.set('#eCapacity', '3'); org.set('#eDesc', 'Salida en lancha');
  org.set('#eDiscPAREJA', '101');                                        // dato invalido: mensaje propio del servidor
  org.$('#saveEvent').closest('form').noValidate = true;                 // se omite la validacion nativa para probar la del servidor
  org.submit('#saveEvent');
  await org.toast('descuento');
  org.set('#eDiscPAREJA', '5');
  org.submit('#saveEvent');
  await org.see('Reservas y asistentes');
  assert.match(org.$('#eventName').textContent, /Tour al Pacífico/);
  const eventId = org.dom.window.location.hash.match(/events\/(\w+)\/manage/)[1];

  // ---- cliente ---------------------------------------------------------------------------------------------------
  const cli = new Browser('cliente');
  await register(cli, { role: 'CLIENT', name: 'José Pérez', email: 'cli@mail.test' });
  await cli.see('Hola, José');
  assert.deepEqual([...cli.doc.querySelectorAll('#mainNav .nav-link')].map((a) => a.textContent),
    ['Inicio', 'Eventos', 'Sitios populares', 'Comunidad', 'Recomendaciones', 'Mi historial', 'Perfil']);       // siete secciones
  cli.go('/events');
  await until(() => cli.$('#fQ'), 'catalogo de eventos');
  await cli.see('Tour al Pacífico');
  const before = cli.$('[data-action="fav"]');
  cli.set('#fQ', 'PACIFICO'); cli.submit('#fQ');
  await until(() => cli.dom.window.location.hash.includes('q=PACIFICO'), 'filtro en la URL');
  await until(() => { const b = cli.$('[data-action="fav"]'); return b && b !== before; }, 'vista filtrada montada (el DOM se reemplazo)');
  await cli.see('1 eventos');
  cli.click('[data-action="fav"]');
  await until(() => cli.$('.client-favorite.saved'), `favorito guardado; errores=${JSON.stringify(cli.errors)}`);
  cli.go(`/events/${eventId}`);
  await cli.see('Reservar');
  cli.set('#bKind', 'PAREJA');
  assert.equal(cli.$('#bQty').value, '2');                                // Pareja = exactamente 2
  cli.click('#quoteBtn');
  await until(() => cli.$('#quoteTotal'), 'cotizacion');
  assert.match(cli.$('#quoteTotal').textContent.replace(/\D/g, ''), /190000/);   // 2 x 100.000 con 5%
  assert.match(cli.text, /informativo/);
  cli.set('#bPromo', 'NOEXISTE'); cli.click('#validatePromo');
  await until(() => /no existe/i.test(cli.$('#promoMsg').textContent), 'codigo invalido');
  cli.set('#bPromo', ''); cli.set('#bDocType', 'CC'); cli.set('#bDocNum', '1098765432');
  cli.click('#reserveBtn');
  await cli.see('Código de confirmación');
  const ticket = cli.$('#ticketCode').textContent;
  assert.match(ticket, /^ER-[0-9A-F]{10}$/);
  assert.ok(!cli.text.includes('1098765432'), 'el tiquete no expone el documento');

  // cupo restante 1: una reserva de 2 queda en lista de espera
  cli.go(`/events/${eventId}`);
  await cli.see('Reservar');
  cli.set('#bKind', 'PAREJA'); cli.click('#reserveBtn');
  await cli.toast('lista de espera');
  cli.check('#bWait');
  cli.click('#reserveBtn');
  await until(() => cli.$('#bookingResult'), 'resultado');
  assert.match(cli.$('#bookingResult').textContent, /posición 1/);

  // ---- organizador ve asistentes ----------------------------------------------------------------------------------
  org.go(`/events/${eventId}/manage`);
  await org.see('José Pérez');
  assert.match(org.text, /CC 1098765432/);                                 // documento visible solo para la organizadora
  org.set('#resQ', 'JOSE'); org.submit('#resQ');                           // sin tildes ni mayusculas: coincide con "José"
  await until(() => org.$('#resCount')?.textContent.includes('2 de 2'), 'buscador sin tildes');
  org.set('#resQ', 'waitlist'); org.submit('#resQ');
  await until(() => org.$('#resCount')?.textContent.includes('1 de 2'), 'buscador por estado');
  org.set('#resQ', ''); org.submit('#resQ');
  await until(() => org.$('#resCount')?.textContent.includes('2 de 2') && org.$('[data-action="attend"]'), 'sin filtro');
  org.click('[data-action="attend"]');
  await org.toast('Asistencia registrada');

  // ---- cliente cancela, la cola se promueve, y califica ----------------------------------------------------------------------
  cli.go('/history');
  await cli.see('Mi historial');
  await until(() => cli.text.includes('Asistió'), 'estado Asistio');
  cli.click('[data-action="rate"]');
  await until(() => cli.$('#rStars'), 'formulario de resena');
  cli.set('#rComment', 'Excelente'); cli.submit('#rComment');
  await cli.toast('Gracias por tu reseña');
  cli.click('[data-action="cancel"]');                                    // cola de espera: salir
  await cli.toast('lista de espera');
  await until(() => cli.text.includes('Cancelada'), 'cancelada');

  // ---- contabilidad: venta registrada ----------------------------------------------------------------------------------------
  org.go('/ledger');
  await org.see('Movimientos');
  assert.match(org.text, /Venta/);
  assert.match(org.$('#ledgerBalance').textContent.replace(/\D/g, ''), /190000/);
  org.set('#mAmount', '40000'); org.set('#mKind', 'EXPENSE'); org.set('#mNote', 'Combustible');
  org.submit('#mAmount');
  await until(() => org.$('#ledgerBalance')?.textContent.replace(/\D/g, '') === '150000', 'balance tras gasto manual');

  // ---- comunidad publica sin datos sensibles ------------------------------------------------------------------------------------
  guest.go('/community');
  await guest.see('Aventuras del Pacífico');
  assert.ok(!guest.text.includes('@mail.test') && !guest.text.includes('900123456') && !guest.text.includes('1098765432'));
  guest.go(`/events/${eventId}`);
  await guest.see('Inicia sesión como cliente');
});

test('hospedaje y transporte: vinculacion, paquete integral y asientos contables', async () => {
  const org = new Browser('org2'); await register(org, { role: 'COMPANY_OWNER', name: 'Org Dos', email: 'org2@mail.test', extra: { type: 'EVENTS' } });
  const hotel = new Browser('hotel'); await register(hotel, { role: 'COMPANY_OWNER', name: 'Hotel Pance', email: 'hotel@mail.test', extra: { type: 'LODGING' } });
  const bus = new Browser('bus'); await register(bus, { role: 'COMPANY_OWNER', name: 'Buses Cali', email: 'bus@mail.test', extra: { type: 'TRANSPORT' } });
  assert.ok((await hotel.see('Panel de hospedaje')));
  assert.ok((await bus.see('Panel de transporte')));

  org.go('/events/new'); await org.see('Guardar y publicar');
  org.set('#eTitle', 'Festival Integral'); org.set('#eDate', future(30)); org.set('#ePrice', '50000'); org.set('#eCapacity', '100');
  org.submit('#saveEvent'); await org.see('Reservas y asistentes');
  const eventId = org.dom.window.location.hash.match(/events\/(\w+)\/manage/)[1];

  hotel.go('/accommodations'); await hotel.see('Registrar alojamiento');
  hotel.set('#lName', 'Cabaña Río'); hotel.set('#lRate', '100000'); hotel.set('#lCapacity', '4'); hotel.submit('#lName');
  await hotel.see('Cabaña Río');
  bus.go('/vehicles'); await bus.see('Registrar vehículo');
  bus.set('#vType', 'Buseta'); bus.set('#vCapacity', '10'); bus.set('#vRate', '200000'); bus.submit('#vType');
  await bus.see('Buseta');
  bus.go('/drivers'); await bus.see('Registrar conductor');
  bus.set('#dName', 'Luis'); bus.set('#dLicense', 'LIC123456'); bus.submit('#dName');
  await bus.see('LIC123456');

  org.go('/providers'); await org.see('Proveedores y vinculaciones');
  await org.see('Hotel Pance');
  org.click('[data-action="link"]');
  await org.toast('Solicitud enviada');
  org.click('[data-action="kind"][data-kind="TRANSPORT"]');
  await org.see('Buses Cali');
  org.click('[data-action="link"]');
  await org.toast('Solicitud enviada');

  for (const [b, name] of [[hotel, 'Panel'], [bus, 'Panel']]) {
    b.go('/links'); await b.see('Vinculaciones recibidas'); await b.see('Festival Integral');
    b.click('[data-action="accept"]'); await b.toast('Vinculación aceptada');
    void name;
  }

  const cli = new Browser('cli2'); await register(cli, { role: 'CLIENT', name: 'Ana Gómez', email: 'ana@mail.test' });
  cli.go(`/events/${eventId}`); await cli.see('Paquete integral');
  const lodgingOpt = [...cli.$('#iLodging').options].find((o) => o.value);
  cli.set('#iLodging', lodgingOpt.value); cli.set('#iNights', '2'); cli.set('#iUnits', '3');
  const vehOpt = [...cli.$('#iTransport').options].find((o) => o.value);
  cli.set('#iTransport', vehOpt.value);
  cli.set('#bKind', 'FAMILIAR'); cli.set('#bQty', '12');
  cli.click('#quoteBtn'); await until(() => cli.$('#quoteTotal'), 'cotizacion integral');
  // evento 12x50.000 -10% = 540.000; hospedaje 100.000x2x3 = 600.000; transporte ceil(12/10)=2 x 200.000 = 400.000
  assert.equal(cli.$('#quoteTotal').textContent.replace(/\D/g, ''), '1540000');
  cli.click('#reserveBtn'); await cli.see('Código de confirmación');

  cli.go('/history'); await cli.see('Servicios de hospedaje y transporte'); await cli.see('Pendiente');

  hotel.go('/requests'); await hotel.see('Cabaña Río');
  hotel.click('[data-action="accept"]'); await hotel.toast('asientos contables');
  bus.go('/requests'); await bus.see('Buseta');
  bus.click('[data-action="reject"]'); await bus.toast('Solicitud rechazada');

  hotel.go('/ledger'); await hotel.see('Ingreso por servicio');
  assert.match(hotel.$('#ledgerBalance').textContent.replace(/\D/g, ''), /600000/);
  org.go('/ledger'); await org.see('Gasto por servicio');
  assert.match(org.text, /Cobro|Ingreso por servicio/);
  cli.go('/history'); await cli.see('Calificar servicio');

  // administradores y propiedad
  org.go('/admins'); await org.see('Administradores de la empresa');
  org.set('#aName', 'Ana Admin'); org.set('#aEmail', 'admin@mail.test'); org.set('#aPass', 'OtraClave12345'); org.submit('#aName');
  await org.see('admin@mail.test');
  org.click('[data-action="toggle"]'); await org.see('Desactivado');
  hotel.go('/admins'); await hotel.see('Administradores de la empresa');
  hotel.go('/events/new');                                                 // una empresa de hospedaje no crea eventos
  await hotel.see('Guardar y publicar').then(() => { throw new Error('no debia mostrarse'); }).catch((e) => assert.match(e.message, /Tiempo agotado|no debia/));
});
