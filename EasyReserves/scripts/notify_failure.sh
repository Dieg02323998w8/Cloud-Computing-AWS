#!/usr/bin/env bash
# Ultimo paso de cada workflow (if: failure()): publica en el topic de alertas con el workflow, la rama, el commit y el enlace.
set -uo pipefail
topic="$(aws ssm get-parameter --name "/easyreserves/${TF_ENVIRONMENT:-prod}/alerts_topic_arn" --query Parameter.Value --output text 2>/dev/null)"
[ -n "$topic" ] || { echo "No se pudo leer el topic de alertas"; exit 0; }
aws sns publish --topic-arn "$topic" --subject "Fallo de pipeline: ${GITHUB_WORKFLOW}" --message "Workflow: ${GITHUB_WORKFLOW}
Rama: ${GITHUB_REF_NAME}
Commit: ${GITHUB_SHA}
Ejecucion: ${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}"
