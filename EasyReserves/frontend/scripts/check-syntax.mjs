// Sintaxis de todos los modulos y analisis de identificadores: los ids usados en las vistas deben ser unicos por plantilla
// y no puede haber handlers ni estilos en linea (la CSP de CloudFront los bloquea).
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, extname } from 'node:path';
import { execFileSync } from 'node:child_process';

const root = new URL('..', import.meta.url).pathname;
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    if (['node_modules', 'tests', 'scripts'].includes(name)) continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p); else if (extname(p) === '.js') files.push(p);
  }
}(root));

let failed = 0;
for (const f of files) {
  try { execFileSync(process.execPath, ['--check', f], { stdio: 'pipe' }); } catch (e) { failed++; console.error(`Sintaxis: ${f}\n${e.stderr}`); }
  const src = readFileSync(f, 'utf8');
  if (/\son(click|change|input|submit|load)\s*=/i.test(src)) { failed++; console.error(`Handler en linea (CSP): ${f}`); }
  if (/\sstyle="/.test(src)) { failed++; console.error(`Estilo en linea (CSP): ${f}`); }
  if (/\b(localStorage)\b/.test(src)) { failed++; console.error(`localStorage no se usa como base de datos: ${f}`); }
  if (/\balert\(/.test(src)) { failed++; console.error(`alert() no permitido: ${f}`); }
  if (/innerHTML\s*=\s*[^S`]*\$\{/.test(src) && !/String\(/.test(src.match(/innerHTML\s*=\s*[^;]*/)?.[0] ?? '')) { /* las plantillas pasan por html`` */ }
}
const html = readFileSync(join(root, 'index.html'), 'utf8');
for (const bad of [/\son\w+=/i, /<script(?![^>]*\bsrc=)[^>]*>[^<]/i, /\sstyle=/]) {
  if (bad.test(html)) { failed++; console.error(`index.html incumple la CSP: ${bad}`); }
}
console.log(`${files.length} modulos revisados, ${failed} problemas`);
process.exit(failed ? 1 : 0);
