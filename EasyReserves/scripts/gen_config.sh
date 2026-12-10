#!/usr/bin/env bash
# Genera frontend/config.js a partir de los parametros SSM que publica Terraform (desacopla ambos pipelines).
set -euo pipefail
env="${1:-prod}"
out="${2:-frontend/config.js}"
get() { aws ssm get-parameter --name "/easyreserves/${env}/$1" --query Parameter.Value --output text; }
cat > "$out" <<JS
window.ER_CONFIG = {
  mode: "aws",
  apiUrl: "$(get api_url)",
  region: "$(get region)",
  userPoolId: "$(get user_pool_id)",
  clientId: "$(get client_id)",
  mediaBase: "/medios"
};
JS
echo "config.js generado para ${env}"
