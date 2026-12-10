import test from 'node:test';
import assert from 'node:assert/strict';
import { JSDOM } from 'jsdom';
import { esc, html, raw, table } from '../../shared/dom.js';
import { Formatter } from '../../shared/Formatter.js';
import { Router } from '../../shared/Router.js';
import { ApiClient, ApiError } from '../../shared/ApiClient.js';
import { AuthService } from '../../shared/AuthService.js';
import { loadConfig } from '../../shared/config.js';
import { Toast } from '../../shared/Toast.js';

test('html escapa todo valor interpolado y respeta fragmentos de confianza', () => {
  const evil = '<img src=x onerror=alert(1)>"\'&';
  assert.equal(String(html`<p>${evil}</p>`), '<p>&lt;img src=x onerror=alert(1)&gt;&quot;&#39;&amp;</p>');
  assert.equal(String(html`<b>${raw('<i>ok</i>')}</b>`), '<b><i>ok</i></b>');
  assert.equal(String(html`${[1, html`<u>${'<'}</u>`]}${null}${false}${undefined}`), '1<u>&lt;</u>');
  assert.match(String(table(['A'], [[evil]])), /&lt;img/);
  assert.equal(esc(null), '');
});

test('Formatter: moneda, estados y fechas', () => {
  assert.match(Formatter.money('360000', 'COP'), /360\.000/);
  assert.match(Formatter.money('12.5', 'USD'), /12,50/);
  assert.equal(Formatter.money(null), '—');
  assert.equal(Formatter.equivalent({ available: false }), 'Conversión no disponible');
  assert.match(Formatter.equivalent({ available: true, total: '90', currency: 'USD' }), /informativo/);
  assert.equal(Formatter.toUtcIso('2030-01-01T10:00').endsWith('Z'), true);
  assert.equal(Formatter.toUtcIso(''), null);
  assert.equal(Formatter.status('WAITLIST'), 'En lista de espera');
  assert.equal(Formatter.stars(3.6), '★★★★☆');
});

test('Router: rutas con parametros, query y orden de coincidencia', () => {
  const seen = [];
  const r = new Router([{ path: '/events/new' }, { path: '/events/:id' }, { path: '/events/:id/manage' }, { path: '/' }], { hashSource: () => '#/events/abc%20d/manage?x=1', onChange: (m) => seen.push(m) });
  r.resolve();
  assert.deepEqual([seen[0].params, seen[0].query], [{ id: 'abc d' }, { x: '1' }]);
  assert.equal(r.match('/events/new').route.path, '/events/new');   // literal antes que :id
  assert.equal(r.match('/events/7').route.path, '/events/:id');
  assert.equal(r.match('/nada'), null);
  assert.equal(Router.build('/events', { q: 'a b', c: '' }), '#/events?q=a+b');
  assert.deepEqual(Router.parse('#/'), { path: '/', query: {} });
});

test('ApiClient: normaliza errores, agrega token, refresca una vez en 401 y reintenta', async () => {
  const calls = [];
  let token = 'old';
  const auth = { getToken: async () => token, refresh: async () => { token = 'new'; return true; }, expire() { throw new Error('no debia expirar'); } };
  const fetchImpl = async (url, opts) => {
    calls.push([url, opts.headers.Authorization]);
    if (opts.headers.Authorization === 'Bearer old') return new Response('{}', { status: 401 });
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  };
  const api = new ApiClient({ baseUrl: 'http://x', auth, fetchImpl });
  assert.deepEqual(await api.get('/a', { q: 'ñ', empty: '' }), { ok: true });
  assert.deepEqual(calls.map((c) => c[1]), ['Bearer old', 'Bearer new']);
  assert.equal(calls[0][0], 'http://x/a?q=%C3%B1');
  const bad = new ApiClient({ baseUrl: '', auth: null, fetchImpl: async () => new Response(JSON.stringify({ error: { code: 'CAPACITY_EXCEEDED', message: 'Sin cupos', request_id: 'r1' } }), { status: 409 }) });
  await assert.rejects(bad.post('/b'), (e) => e instanceof ApiError && e.code === 'CAPACITY_EXCEEDED' && e.requestId === 'r1' && e.status === 409);
  const down = new ApiClient({ fetchImpl: async () => { throw new TypeError('fail'); } });
  await assert.rejects(down.get('/c'), (e) => e.code === 'NETWORK');
  const key = new ApiClient({ fetchImpl: async (u, o) => new Response(JSON.stringify({ k: o.headers['Idempotency-Key'] }), { status: 201 }) });
  assert.deepEqual(await key.book('/x', {}, 'abc'), { k: 'abc' });
});

test('AuthService (Cognito): llamadas a cognito-idp, sesion en sessionStorage y errores en espanol', async () => {
  const dom = new JSDOM('', { url: 'http://localhost' });
  const sent = [];
  const fetchImpl = async (url, opts) => {
    const target = opts.headers['X-Amz-Target'].split('.').pop();
    sent.push({ url, target, body: JSON.parse(opts.body) });
    if (target === 'InitiateAuth' && sent.at(-1).body.AuthParameters?.PASSWORD === 'mala') return new Response(JSON.stringify({ __type: 'NotAuthorizedException' }), { status: 400 });
    if (target === 'InitiateAuth') return new Response(JSON.stringify({ AuthenticationResult: { IdToken: 'i', AccessToken: 'a', RefreshToken: 'r', ExpiresIn: 3600 } }), { status: 200 });
    return new Response('{}', { status: 200 });
  };
  let now = 1_000_000;
  const auth = new AuthService({ mode: 'aws', region: 'us-east-1', clientId: 'cid' }, { storage: dom.window.sessionStorage, fetchImpl, now: () => now });
  await auth.signUp(' A@B.co ', 'Clave12345');
  assert.deepEqual([sent[0].url, sent[0].body.Username, sent[0].body.ClientId], ['https://cognito-idp.us-east-1.amazonaws.com/', 'a@b.co', 'cid']);
  await assert.rejects(auth.login('a@b.co', 'mala'), /incorrectos/);
  await auth.login('a@b.co', 'Clave12345');
  assert.equal(auth.isAuthenticated(), true);
  assert.equal(JSON.parse(dom.window.sessionStorage.getItem('er.session')).idToken, 'i');
  assert.equal(globalThis.localStorage, undefined);          // el token nunca va a localStorage
  now += 3_590_000;                                             // a punto de vencer: getToken renueva
  await auth.getToken();
  assert.equal(sent.at(-1).body.AuthFlow, 'REFRESH_TOKEN_AUTH');
  await auth.logout();
  assert.equal(auth.isAuthenticated(), false);
  assert.equal(sent.at(-1).target, 'GlobalSignOut');
});

test('Toast usa textContent (nunca HTML) y config exige config.js', () => {
  const dom = new JSDOM('<div id="t"></div>');
  globalThis.document = dom.window.document;
  const t = new Toast(dom.window.document.getElementById('t'));
  t.error('<b>x</b>');
  assert.equal(dom.window.document.querySelector('.toast').innerHTML, '&lt;b&gt;x&lt;/b&gt;');
  assert.throws(() => loadConfig(undefined), /config\.js/);
  assert.equal(loadConfig({ mode: 'local' }).mediaBase, '/medios');
});
