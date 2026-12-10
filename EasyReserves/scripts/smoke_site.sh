#!/usr/bin/env bash
# Prueba de humo posterior al despliegue: index.html 200, config.js con los valores esperados y /health de cada Lambda.
set -euo pipefail
env="${1:-prod}"
get() { aws ssm get-parameter --name "/easyreserves/${env}/$1" --query Parameter.Value --output text; }
domain="$(get cloudfront_domain)"; api="$(get api_url)"; pool="$(get user_pool_id)"
code=$(curl -s -o /dev/null -w "%{http_code}" "https://${domain}/index.html")
[ "$code" = "200" ] || { echo "index.html respondio $code"; exit 1; }
curl -fsS "https://${domain}/config.js" | grep -q "$pool" || { echo "config.js no contiene el user pool esperado"; exit 1; }
for s in core client events lodging transport; do
  curl -fsS "${api}/${s}/health" | grep -q '"status":"ok"' || { echo "/${s}/health fallo"; exit 1; }
done
echo "humo OK: https://${domain}"
