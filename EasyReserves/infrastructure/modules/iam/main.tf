variable "prefix" {
  type = string
}

variable "services" {
  description = "Mapa de servicios Lambda (core, client, events, lodging, transport)."
  type        = any
}

variable "permissions" {
  description = "Contenido de backend/shared/permissions.json (matriz R/W por tabla y servicio)."
  type        = any
}

variable "table_arns" {
  type = map(string)
}

variable "sns_topic_arn" {
  type = string
}

variable "user_pool_arn" {
  type = string
}

variable "media_bucket_arn" {
  type = string
}

variable "docs_key_arn" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  read_actions  = ["dynamodb:GetItem", "dynamodb:Query", "dynamodb:BatchGetItem"]
  write_actions = ["dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem"]

  # tabla => modo, solo para las tablas a las que el servicio tiene acceso
  grants = {
    for s, _ in var.services : s => {
      for t, g in var.permissions.tables : t => g[s] if contains(keys(g), s)
    }
  }

  # Cada Lambda recibe solo lo que aparece en la matriz. Los indices (/index/*) van aparte.
  read_resources = {
    for s, g in local.grants : s => flatten([
      for t, m in g : [var.table_arns[t], "${var.table_arns[t]}/index/*"] if strcontains(m, "R")
    ])
  }
  write_resources = {
    for s, g in local.grants : s => [for t, m in g : var.table_arns[t] if strcontains(m, "W")]
  }
  scan_resources = {
    for s, _ in var.services : s => [for t in try(var.permissions.scan[s], []) : var.table_arns[t]]
  }

  kms_actions = {
    core   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey"]
    client = ["kms:Encrypt", "kms:GenerateDataKey*", "kms:DescribeKey"]
    events = ["kms:Decrypt", "kms:DescribeKey"]
  }

  topic_subscription_arns = "${var.sns_topic_arn}:*"
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "service" {
  for_each = var.services

  statement {
    sid = "Logs"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["arn:aws:logs:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:log-group:/aws/lambda/${var.prefix}-${each.key}:*"]
  }

  dynamic "statement" {
    for_each = length(local.read_resources[each.key]) > 0 ? [1] : []

    content {
      sid       = "DynamoLectura"
      actions   = local.read_actions
      resources = local.read_resources[each.key]
    }
  }

  dynamic "statement" {
    for_each = length(local.write_resources[each.key]) > 0 ? [1] : []

    content {
      sid       = "DynamoEscritura"
      actions   = local.write_actions
      resources = local.write_resources[each.key]
    }
  }

  dynamic "statement" {
    for_each = length(local.scan_resources[each.key]) > 0 ? [1] : []

    content {
      sid       = "DynamoScan"
      actions   = ["dynamodb:Scan"]
      resources = local.scan_resources[each.key]
    }
  }

  statement {
    sid       = "PublicarAvisos"
    actions   = ["sns:Publish"]
    resources = [var.sns_topic_arn]
  }

  dynamic "statement" {
    for_each = contains(var.permissions.sns_subscribe, each.key) ? [1] : []

    content {
      sid = "SuscripcionesSNS"
      actions = [
        "sns:Subscribe",
        "sns:Unsubscribe",
        "sns:ListSubscriptionsByTopic",
        "sns:GetSubscriptionAttributes",
      ]
      resources = [var.sns_topic_arn, local.topic_subscription_arns]
    }
  }

  dynamic "statement" {
    for_each = contains(var.permissions.cognito_admin, each.key) ? [1] : []

    content {
      sid = "CognitoAdministracion"
      actions = [
        "cognito-idp:AdminAddUserToGroup",
        "cognito-idp:AdminUpdateUserAttributes",
        "cognito-idp:AdminCreateUser",
        "cognito-idp:AdminSetUserPassword",
        "cognito-idp:AdminDisableUser",
        "cognito-idp:AdminEnableUser",
        "cognito-idp:AdminUserGlobalSignOut",
        "cognito-idp:AdminGetUser",
        "cognito-idp:AdminListGroupsForUser",
      ]
      resources = [var.user_pool_arn]
    }
  }

  dynamic "statement" {
    for_each = contains(var.permissions.media_put, each.key) ? [1] : []

    content {
      sid       = "SubidaDeImagenes"
      actions   = ["s3:PutObject"]
      resources = ["${var.media_bucket_arn}/*"]
    }
  }

  dynamic "statement" {
    for_each = contains(var.permissions.kms_documents, each.key) ? [1] : []

    content {
      sid       = "ClaveDeDocumentos"
      actions   = local.kms_actions[each.key]
      resources = [var.docs_key_arn]
    }
  }
}

resource "aws_iam_role" "service" {
  for_each = var.services

  name               = "${var.prefix}-${each.key}-lambda"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = merge(var.tags, { Service = each.key })
}

resource "aws_iam_role_policy" "service" {
  for_each = var.services

  name   = "permisos-minimos"
  role   = aws_iam_role.service[each.key].id
  policy = data.aws_iam_policy_document.service[each.key].json
}

output "role_arns" {
  value = { for k, r in aws_iam_role.service : k => r.arn }
}
