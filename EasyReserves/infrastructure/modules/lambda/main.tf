variable "prefix" {
  type = string
}

variable "services" {
  description = "Mapa de servicios: memoria, timeout y variables propias."
  type        = any
}

variable "role_arns" {
  type = map(string)
}

variable "environment" {
  description = "Variables de entorno comunes a todas las funciones."
  type        = map(string)
}

variable "architecture" {
  type    = string
  default = "arm64"
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "alias_name" {
  type    = string
  default = "live"
}

variable "tags" {
  type    = map(string)
  default = {}
}

# Paquete inicial de marcador: Terraform crea la funcion y el pipeline de la aplicacion
# publica el codigo real. ignore_changes evita que un apply pise el despliegue.
data "archive_file" "placeholder" {
  for_each = var.services

  type        = "zip"
  output_path = "${path.module}/placeholder-${each.key}.zip"

  source {
    filename = "${each.key}/__init__.py"
    content  = "# marcador: el codigo real lo publica deploy-backend\n"
  }

  source {
    filename = "${each.key}/handler.py"
    content  = <<-PY
      import json


      def handler(event, context):
          return {
              "statusCode": 503,
              "headers": {"content-type": "application/json"},
              "body": json.dumps({"error": {"code": "NOT_DEPLOYED", "message": "Ejecuta deploy-backend"}}),
          }
    PY
  }
}

resource "aws_cloudwatch_log_group" "this" {
  for_each = var.services

  name              = "/aws/lambda/${var.prefix}-${each.key}"
  retention_in_days = var.log_retention_days
  tags              = merge(var.tags, { Service = each.key })
}

resource "aws_lambda_function" "this" {
  for_each = var.services

  function_name    = "${var.prefix}-${each.key}"
  role             = var.role_arns[each.key]
  runtime          = "python3.12"
  architectures    = [var.architecture]
  handler          = "${each.key}.handler.handler"
  memory_size      = each.value.memory
  timeout          = each.value.timeout
  filename         = data.archive_file.placeholder[each.key].output_path
  source_code_hash = data.archive_file.placeholder[each.key].output_base64sha256
  publish          = true

  environment {
    variables = merge(var.environment, try(each.value.environment, {}))
  }

  tags = merge(var.tags, { Service = each.key })

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }
}

# API Gateway y EventBridge apuntan al alias: el pipeline prueba la version nueva y
# solo despues mueve el alias, asi un despliegue fallido no afecta a los usuarios.
resource "aws_lambda_alias" "live" {
  for_each = var.services

  name             = var.alias_name
  function_name    = aws_lambda_function.this[each.key].function_name
  function_version = aws_lambda_function.this[each.key].version

  lifecycle {
    ignore_changes = [function_version]
  }
}

output "function_names" {
  value = { for k, f in aws_lambda_function.this : k => f.function_name }
}

output "function_arns" {
  value = { for k, f in aws_lambda_function.this : k => f.arn }
}

output "alias_arns" {
  value = { for k, a in aws_lambda_alias.live : k => a.arn }
}

output "alias_invoke_arns" {
  value = { for k, a in aws_lambda_alias.live : k => a.invoke_arn }
}

output "alias_name" {
  value = var.alias_name
}

output "log_group_names" {
  value = { for k, g in aws_cloudwatch_log_group.this : k => g.name }
}
