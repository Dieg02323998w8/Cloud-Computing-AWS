variable "prefix" {
  type = string
}

variable "schedule" {
  description = "Expresion de la tarea diaria de tasas de cambio (UTC)."
  type        = string
  default     = "cron(0 6 * * ? *)"
}

variable "target_function_name" {
  type = string
}

variable "target_alias_arn" {
  type = string
}

variable "alias_name" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_cloudwatch_event_rule" "fx_daily" {
  name                = "${var.prefix}-tasas-fx-diarias"
  description         = "Actualiza las tasas de cambio una vez al dia (funcion core)."
  schedule_expression = var.schedule
  tags                = var.tags
}

resource "aws_cloudwatch_event_target" "core" {
  rule = aws_cloudwatch_event_rule.fx_daily.name
  arn  = var.target_alias_arn

  retry_policy {
    maximum_retry_attempts       = 2
    maximum_event_age_in_seconds = 3600
  }
}

resource "aws_lambda_permission" "events" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = var.target_function_name
  qualifier     = var.alias_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.fx_daily.arn
}

output "rule_arn" {
  value = aws_cloudwatch_event_rule.fx_daily.arn
}
