output "state_bucket" {
  description = "Bucket del estado. Cargar como variable de GitHub TF_STATE_BUCKET."
  value       = aws_s3_bucket.state.bucket
}

output "state_key" {
  description = "Clave del estado del entorno (se pasa con -backend-config)."
  value       = local.state_key
}

output "role_plan_arn" {
  description = "Variable de GitHub AWS_ROLE_PLAN."
  value       = aws_iam_role.github["plan"].arn
}

output "role_infra_arn" {
  description = "Variable de GitHub AWS_ROLE_INFRA."
  value       = aws_iam_role.github["infra"].arn
}

output "role_app_arn" {
  description = "Variable de GitHub AWS_ROLE_APP."
  value       = aws_iam_role.github["app"].arn
}

output "github_variables" {
  description = "Resumen listo para copiar en Settings > Secrets and variables > Actions > Variables."
  value = {
    AWS_REGION      = var.region
    TF_STATE_BUCKET = aws_s3_bucket.state.bucket
    AWS_ROLE_PLAN   = aws_iam_role.github["plan"].arn
    AWS_ROLE_INFRA  = aws_iam_role.github["infra"].arn
    AWS_ROLE_APP    = aws_iam_role.github["app"].arn
    TF_ENVIRONMENT  = var.environment
  }
}
