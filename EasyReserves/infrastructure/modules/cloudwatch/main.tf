variable "prefix" {
  type = string
}

variable "function_names" {
  type = map(string)
}

variable "function_timeouts" {
  description = "Timeout en segundos por servicio (para la alarma de duracion p95)."
  type        = map(number)
}

variable "log_group_names" {
  type = map(string)
}

variable "api_id" {
  type = string
}

variable "critical_tables" {
  description = "Tablas con alarmas de errores y limitaciones de DynamoDB (nombre real por clave logica)."
  type        = map(string)
}

variable "alerts_topic_arn" {
  type = string
}

variable "bookings_failed_threshold" {
  type    = number
  default = 10
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_region" "current" {}

locals {
  actions    = [var.alerts_topic_arn]
  namespace  = "EasyReserves"
  services   = keys(var.function_names)
  dynamo_ops = ["GetItem", "PutItem", "UpdateItem", "Query", "TransactWriteItems"]

  dynamo_alarms = {
    for pair in setproduct(keys(var.critical_tables), ["SystemErrors", "ThrottledRequests"]) :
    "${pair[0]}-${pair[1]}" => { table = var.critical_tables[pair[0]], metric = pair[1] }
  }
}

# ---------------- Lambda (por funcion) ----------------
resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  for_each = var.function_names

  alarm_name          = "${var.prefix}-${each.key}-errores"
  alarm_description   = "La Lambda ${each.key} registro errores."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "lambda_throttles" {
  for_each = var.function_names

  alarm_name          = "${var.prefix}-${each.key}-limitaciones"
  alarm_description   = "La Lambda ${each.key} fue limitada (throttling)."
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = { FunctionName = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "lambda_duration" {
  for_each = var.function_names

  alarm_name          = "${var.prefix}-${each.key}-duracion-p95"
  alarm_description   = "La duracion p95 de ${each.key} supera el 80% del tiempo maximo."
  namespace           = "AWS/Lambda"
  metric_name         = "Duration"
  dimensions          = { FunctionName = each.value }
  extended_statistic  = "p95"
  period              = 300
  evaluation_periods  = 2
  threshold           = var.function_timeouts[each.key] * 1000 * 0.8
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

# Errores registrados por la aplicacion (nivel ERROR en los logs JSON).
resource "aws_cloudwatch_log_metric_filter" "errors" {
  for_each = var.log_group_names

  name           = "${var.prefix}-${each.key}-errores-log"
  log_group_name = each.value
  pattern        = "{ $.level = \"ERROR\" }"

  metric_transformation {
    name      = "ErrorLogs"
    namespace = "${local.namespace}/Logs"
    value     = "1"
    unit      = "Count"
    dimensions = {
      Service = "$.service"
    }
  }
}

# ---------------- API Gateway ----------------
resource "aws_cloudwatch_metric_alarm" "api_5xx" {
  alarm_name          = "${var.prefix}-api-5xx"
  alarm_description   = "La API devolvio errores 5xx."
  namespace           = "AWS/ApiGateway"
  metric_name         = "5xx"
  dimensions          = { ApiId = var.api_id }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

# ---------------- DynamoDB (tablas criticas, suma de operaciones principales) ----------------
resource "aws_cloudwatch_metric_alarm" "dynamodb" {
  for_each = local.dynamo_alarms

  alarm_name          = "${var.prefix}-dynamodb-${each.key}"
  alarm_description   = "${each.value.metric} en ${each.value.table}."
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags

  metric_query {
    id          = "total"
    expression  = join("+", [for i, op in local.dynamo_ops : "m${i}"])
    label       = each.value.metric
    return_data = true
  }

  dynamic "metric_query" {
    for_each = local.dynamo_ops

    content {
      id = "m${metric_query.key}"

      metric {
        namespace   = "AWS/DynamoDB"
        metric_name = each.value.metric
        period      = 300
        stat        = "Sum"
        dimensions  = { TableName = each.value.table, Operation = metric_query.value }
      }
    }
  }
}

# ---------------- Metricas personalizadas (EMF) ----------------
resource "aws_cloudwatch_metric_alarm" "custom_sum" {
  for_each = toset(["NotificationFailures", "InternalErrors"])

  alarm_name          = "${var.prefix}-${lower(each.value)}"
  alarm_description   = "${each.value} > 0 en cualquier servicio."
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags

  metric_query {
    id          = "total"
    expression  = join("+", [for i, s in local.services : "m${i}"])
    label       = each.value
    return_data = true
  }

  dynamic "metric_query" {
    for_each = local.services

    content {
      id = "m${metric_query.key}"

      metric {
        namespace   = local.namespace
        metric_name = each.value
        period      = 300
        stat        = "Sum"
        dimensions  = { Service = metric_query.value }
      }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "fx_refresh" {
  alarm_name          = "${var.prefix}-fallo-tasas-fx"
  alarm_description   = "La actualizacion diaria de tasas de cambio fallo."
  namespace           = local.namespace
  metric_name         = "FxRefreshFailures"
  dimensions          = { Service = "core" }
  statistic           = "Sum"
  period              = 86400
  evaluation_periods  = 1
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "bookings_failed" {
  alarm_name          = "${var.prefix}-reservas-fallidas"
  alarm_description   = "Aumento sostenido de reservas fallidas."
  namespace           = local.namespace
  metric_name         = "BookingsFailed"
  dimensions          = { Service = "client" }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  threshold           = var.bookings_failed_threshold
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags
}

# Pico anomalo de reservas por minuto (banda de deteccion de anomalias).
resource "aws_cloudwatch_metric_alarm" "bookings_spike" {
  alarm_name          = "${var.prefix}-pico-de-reservas"
  alarm_description   = "Tasa de reservas por encima de la banda esperada."
  comparison_operator = "GreaterThanUpperThreshold"
  evaluation_periods  = 2
  threshold_metric_id = "banda"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.actions
  tags                = var.tags

  metric_query {
    id          = "banda"
    expression  = "ANOMALY_DETECTION_BAND(reservas, 3)"
    label       = "Reservas esperadas"
    return_data = true
  }

  metric_query {
    id          = "reservas"
    return_data = true

    metric {
      namespace   = local.namespace
      metric_name = "BookingsCreated"
      period      = 300
      stat        = "Sum"
      dimensions  = { Service = "client" }
    }
  }
}

# ---------------- Panel ----------------
resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = "${var.prefix}-panel"

  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title = "Reservas (por 5 min)", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300
          metrics = [
            [local.namespace, "BookingsCreated", "Service", "client"],
            [local.namespace, "BookingsFailed", "Service", "client"],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title = "Lista de espera", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300
          metrics = [
            [local.namespace, "WaitlistAdded", "Service", "client"],
            [local.namespace, "WaitlistPromoted", "Service", "client"],
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title   = "Errores de Lambda", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300
          metrics = [for s, f in var.function_names : ["AWS/Lambda", "Errors", "FunctionName", f]]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title   = "Duracion p95 de Lambda (ms)", region = data.aws_region.current.name, view = "timeSeries", stat = "p95", period = 300
          metrics = [for s, f in var.function_names : ["AWS/Lambda", "Duration", "FunctionName", f]]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6
        properties = {
          title = "API: 4xx y 5xx", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 300
          metrics = [
            ["AWS/ApiGateway", "4xx", "ApiId", var.api_id],
            ["AWS/ApiGateway", "5xx", "ApiId", var.api_id],
          ]
        }
      },
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6
        properties = {
          title = "Notificaciones y tasas FX", region = data.aws_region.current.name, view = "timeSeries", stat = "Sum", period = 3600
          metrics = [
            [local.namespace, "NotificationFailures", "Service", "client"],
            [local.namespace, "FxRefreshFailures", "Service", "core"],
          ]
        }
      },
    ]
  })
}

output "alarm_arns" {
  value = concat(
    [for a in aws_cloudwatch_metric_alarm.lambda_errors : a.arn],
    [for a in aws_cloudwatch_metric_alarm.lambda_throttles : a.arn],
    [for a in aws_cloudwatch_metric_alarm.lambda_duration : a.arn],
    [for a in aws_cloudwatch_metric_alarm.dynamodb : a.arn],
    [for a in aws_cloudwatch_metric_alarm.custom_sum : a.arn],
    [aws_cloudwatch_metric_alarm.api_5xx.arn, aws_cloudwatch_metric_alarm.fx_refresh.arn,
    aws_cloudwatch_metric_alarm.bookings_failed.arn, aws_cloudwatch_metric_alarm.bookings_spike.arn],
  )
}

output "dashboard_name" {
  value = aws_cloudwatch_dashboard.this.dashboard_name
}
