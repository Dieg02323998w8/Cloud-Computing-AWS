variable "prefix" {
  type = string
}

variable "platform_admin_emails" {
  description = "Administradores de plataforma: reciben copia de cada reserva (filtro recipient_id = ADMIN)."
  type        = list(string)
  default     = []
}

variable "alert_emails" {
  description = "Equipo tecnico: recibe alarmas de CloudWatch y fallos de pipeline."
  type        = list(string)
  default     = []
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# --- topic de confirmaciones: un mensaje por destinatario, filtrado por recipient_id ---
resource "aws_sns_topic" "confirmations" {
  name         = "${var.prefix}-confirmaciones"
  display_name = "EasyReserves"
  tags         = var.tags
}

# Los administradores de plataforma solo reciben los mensajes con recipient_id = ADMIN.
# Un filtro propio evita copias duplicadas de los avisos de cliente y de empresa.
resource "aws_sns_topic_subscription" "platform_admins" {
  for_each = toset(var.platform_admin_emails)

  topic_arn     = aws_sns_topic.confirmations.arn
  protocol      = "email"
  endpoint      = each.value
  filter_policy = jsonencode({ recipient_id = ["ADMIN"] })
}

# --- topic de alertas tecnicas ---
resource "aws_sns_topic" "alerts" {
  name         = "${var.prefix}-alertas"
  display_name = "EasyReserves alertas"
  tags         = var.tags
}

data "aws_iam_policy_document" "alerts" {
  statement {
    sid       = "AlarmasDeCloudWatch"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:cloudwatch:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:alarm:${var.prefix}-*"]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.alerts.json
}

resource "aws_sns_topic_subscription" "alerts" {
  for_each = toset(var.alert_emails)

  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = each.value
}

output "confirmations_arn" {
  value = aws_sns_topic.confirmations.arn
}

output "alerts_arn" {
  value = aws_sns_topic.alerts.arn
}
