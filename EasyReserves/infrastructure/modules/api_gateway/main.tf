variable "prefix" {
  type = string
}

variable "services" {
  type = any
}

variable "function_names" {
  type = map(string)
}

variable "alias_name" {
  type = string
}

variable "alias_invoke_arns" {
  type = map(string)
}

variable "cors_origin" {
  description = "Origen permitido (https://<dominio de CloudFront>)."
  type        = string
}

variable "user_pool_id" {
  type = string
}

variable "client_id" {
  type = string
}

variable "public_routes" {
  description = "Rutas sin autenticacion: lista de { route, service }."
  type        = list(object({ route = string, service = string }))
}

variable "authorized_literal_routes" {
  description = "Rutas literales autenticadas que de otro modo las tomaria una ruta publica con parametro (p. ej. GET /events/mine)."
  type        = list(object({ route = string, service = string }))
  default     = []
}

variable "throttle_rate_limit" {
  type    = number
  default = 50
}

variable "throttle_burst_limit" {
  type    = number
  default = 100
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_region" "current" {}

locals {
  authorized_routes = merge(
    { for k, v in var.services : "ANY ${v.prefix}/{proxy+}" => k },
    { for k, v in var.services : "ANY ${v.prefix}" => k if try(v.root_route, false) },
    { for r in var.authorized_literal_routes : r.route => r.service },
  )
  public_routes = { for r in var.public_routes : r.route => r.service }
}

resource "aws_apigatewayv2_api" "this" {
  name          = "${var.prefix}-api"
  protocol_type = "HTTP"
  tags          = var.tags

  cors_configuration {
    allow_origins  = [var.cors_origin]
    allow_methods  = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    allow_headers  = ["Authorization", "Content-Type", "Idempotency-Key"]
    expose_headers = ["x-request-id"]
    max_age        = 600
  }
}

resource "aws_apigatewayv2_authorizer" "jwt" {
  api_id           = aws_apigatewayv2_api.this.id
  name             = "cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    audience = [var.client_id]
    issuer   = "https://cognito-idp.${data.aws_region.current.name}.amazonaws.com/${var.user_pool_id}"
  }
}

resource "aws_apigatewayv2_integration" "this" {
  for_each = var.services

  api_id                 = aws_apigatewayv2_api.this.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.alias_invoke_arns[each.key]
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "authorized" {
  for_each = local.authorized_routes

  api_id             = aws_apigatewayv2_api.this.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.this[each.value].id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.jwt.id
}

resource "aws_apigatewayv2_route" "public" {
  for_each = local.public_routes

  api_id             = aws_apigatewayv2_api.this.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.this[each.value].id}"
  authorization_type = "NONE"
}

resource "aws_cloudwatch_log_group" "access" {
  name              = "/aws/apigateway/${var.prefix}-api"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.this.id
  name        = "$default"
  auto_deploy = true
  tags        = var.tags

  default_route_settings {
    throttling_rate_limit  = var.throttle_rate_limit
    throttling_burst_limit = var.throttle_burst_limit
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.access.arn
    format = jsonencode({
      requestId        = "$context.requestId", ip = "$context.identity.sourceIp", method = "$context.httpMethod",
      route            = "$context.routeKey", status = "$context.status", latency = "$context.responseLatency",
      integrationError = "$context.integrationErrorMessage",
    })
  }
}

resource "aws_lambda_permission" "invoke" {
  for_each = var.services

  statement_id  = "AllowApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = var.function_names[each.key]
  qualifier     = var.alias_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.this.execution_arn}/*/*"
}

output "api_id" {
  value = aws_apigatewayv2_api.this.id
}

output "url" {
  value = aws_apigatewayv2_api.this.api_endpoint
}
