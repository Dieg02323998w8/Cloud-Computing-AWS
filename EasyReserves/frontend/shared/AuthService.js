// Autenticacion: Cognito (modo "aws", por la API publica de cognito-idp, sin SDK) o simulada (modo "local").
export class AuthError extends Error {}

const COGNITO_ERRORS = {
  UsernameExistsException: 'Ese correo ya está registrado.',
  InvalidPasswordException: 'La contraseña no cumple la política: mínimo 10 caracteres con mayúscula, minúscula y número.',
  InvalidParameterException: 'Revisa los datos ingresados.',
  CodeMismatchException: 'El código no es correcto.',
  ExpiredCodeException: 'El código venció. Solicita uno nuevo.',
  NotAuthorizedException: 'Correo o contraseña incorrectos.',
  UserNotConfirmedException: 'Debes confirmar tu correo con el código que te enviamos.',
  UserNotFoundException: 'Correo o contraseña incorrectos.',
  LimitExceededException: 'Demasiados intentos. Espera unos minutos.',
  TooManyRequestsException: 'Demasiados intentos. Espera unos minutos.',
  TooManyFailedAttemptsException: 'Demasiados intentos. Espera unos minutos.',
};

const KEY = 'er.session';

export class AuthService {
  constructor(config, { storage = globalThis.sessionStorage, fetchImpl, now = () => Date.now() } = {}) {
    this.config = config;
    this.storage = storage; // sessionStorage: el token no persiste al cerrar la pestana
    this.fetch = fetchImpl || ((...a) => globalThis.fetch(...a));
    this.now = now;
    this.onExpire = null;
  }

  get local() { return this.config.mode === 'local'; }

  get session() {
    try { return JSON.parse(this.storage.getItem(KEY) || 'null'); } catch { return null; }
  }

  set session(value) {
    if (value) this.storage.setItem(KEY, JSON.stringify(value)); else this.storage.removeItem(KEY);
  }

  isAuthenticated() { return !!this.session?.idToken; }

  claims() {
    const t = this.session?.idToken;
    if (!t || t.startsWith('local:')) return {};
    try { return JSON.parse(atob(t.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))); } catch { return {}; }
  }

  // ---- transporte ---------------------------------------------------------------
  async cognito(target, payload) {
    let res;
    try {
      res = await this.fetch(`https://cognito-idp.${this.config.region}.amazonaws.com/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-amz-json-1.1', 'X-Amz-Target': `AWSCognitoIdentityProviderService.${target}` },
        body: JSON.stringify({ ClientId: this.config.clientId, ...payload }),
      });
    } catch { throw new AuthError('No se pudo conectar con el servicio de cuentas.'); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new AuthError(COGNITO_ERRORS[String(data.__type || '').split('#').pop()] || 'No se pudo completar la operación.');
    return data;
  }

  async localCall(action, payload) {
    let res;
    try {
      res = await this.fetch(`${this.config.apiUrl}/local-auth/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    } catch { throw new AuthError('No se pudo conectar con el servidor local.'); }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new AuthError(data.error?.message || 'No se pudo completar la operación.');
    return data;
  }

  // ---- operaciones ----------------------------------------------------------------
  async signUp(email, password) {
    email = email.trim().toLowerCase();
    if (this.local) { const d = await this.localCall('signup', { email, password }); return { needsConfirmation: true, hint: d.hint }; }
    await this.cognito('SignUp', { Username: email, Password: password, UserAttributes: [{ Name: 'email', Value: email }] });
    return { needsConfirmation: true };
  }

  async confirm(email, code) {
    email = email.trim().toLowerCase();
    if (this.local) return this.localCall('confirm', { email, code });
    return this.cognito('ConfirmSignUp', { Username: email, ConfirmationCode: code.trim() });
  }

  async resendCode(email) {
    if (this.local) return {};
    return this.cognito('ResendConfirmationCode', { Username: email.trim().toLowerCase() });
  }

  async login(email, password) {
    email = email.trim().toLowerCase();
    if (this.local) {
      const d = await this.localCall('login', { email, password });
      this.session = { idToken: d.id_token, refreshToken: d.refresh_token, expiresAt: this.now() + d.expires_in * 1000, email };
      return this.session;
    }
    const d = await this.cognito('InitiateAuth', { AuthFlow: 'USER_PASSWORD_AUTH', AuthParameters: { USERNAME: email, PASSWORD: password } });
    const r = d.AuthenticationResult;
    this.session = { idToken: r.IdToken, accessToken: r.AccessToken, refreshToken: r.RefreshToken, expiresAt: this.now() + r.ExpiresIn * 1000, email };
    return this.session;
  }

  /** Renueva el token (necesario tras completar el perfil para que incluya el grupo). */
  async refresh() {
    const s = this.session;
    if (!s?.refreshToken) return false;
    try {
      if (this.local) {
        const d = await this.localCall('refresh', { refresh_token: s.refreshToken });
        this.session = { ...s, idToken: d.id_token, expiresAt: this.now() + d.expires_in * 1000 };
      } else {
        const d = await this.cognito('InitiateAuth', { AuthFlow: 'REFRESH_TOKEN_AUTH', AuthParameters: { REFRESH_TOKEN: s.refreshToken } });
        const r = d.AuthenticationResult;
        this.session = { ...s, idToken: r.IdToken, accessToken: r.AccessToken, expiresAt: this.now() + r.ExpiresIn * 1000 };
      }
      return true;
    } catch { return false; }
  }

  async getToken() {
    const s = this.session;
    if (!s) return null;
    if (s.expiresAt && s.expiresAt - this.now() < 60_000) await this.refresh();
    return this.session?.idToken || null;
  }

  expire() {
    this.session = null;
    this.onExpire?.();
  }

  async logout() {
    const s = this.session;
    this.session = null;
    if (!this.local && s?.accessToken) {
      try { await this.cognito('GlobalSignOut', { AccessToken: s.accessToken }); } catch { /* sesion local ya cerrada */ }
    }
  }

  async forgotPassword(email) {
    email = email.trim().toLowerCase();
    if (this.local) return this.localCall('forgot', { email });
    return this.cognito('ForgotPassword', { Username: email });
  }

  async resetPassword(email, code, password) {
    email = email.trim().toLowerCase();
    if (this.local) return this.localCall('reset', { email, code, password });
    return this.cognito('ConfirmForgotPassword', { Username: email, ConfirmationCode: code.trim(), Password: password });
  }
}
