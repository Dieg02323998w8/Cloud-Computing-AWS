output "cloudfront_url" {
  description = "Direccion de la aplicacion."
  value       = "https://${module.cloudfront.domain_name}"
}

output "api_url" {
  value = module.api_gateway.url
}

output "user_pool_id" {
  value = module.cognito.user_pool_id
}

output "user_pool_client_id" {
  value = module.cognito.client_id
}

output "frontend_bucket" {
  value = module.s3_frontend.bucket_name
}

output "media_bucket" {
  value = module.s3_media.bucket_name
}

output "distribution_id" {
  value = module.cloudfront.distribution_id
}

output "alerts_topic_arn" {
  value = module.sns.alerts_arn
}

output "lambda_function_names" {
  value = module.lambda.function_names
}

output "dashboard" {
  value = module.cloudwatch.dashboard_name
}

output "dynamodb_tables" {
  value = module.dynamodb.names
}
