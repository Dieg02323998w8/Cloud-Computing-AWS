export function loadConfig(source = globalThis.window?.ER_CONFIG) {
  if (!source) throw new Error('Falta config.js: ejecuta el despliegue del frontend o el servidor local.');
  return { mode: 'aws', apiUrl: '', region: 'us-east-1', userPoolId: '', clientId: '', mediaBase: '/medios', ...source };
}
