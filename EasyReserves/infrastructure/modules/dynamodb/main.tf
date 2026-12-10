variable "prefix" {
  description = "Prefijo de los nombres de tabla (por ejemplo er-prod-)."
  type        = string
}

variable "tables" {
  description = "Mapa de tablas (backend/shared/tables.json): clave, atributos de clave, indices, TTL y PITR."
  type        = any
}

variable "kms_key_arn" {
  description = "Clave administrada por el cliente para las tablas marcadas con cmk."
  type        = string
}

variable "deletion_protection" {
  type    = bool
  default = true
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_dynamodb_table" "this" {
  for_each = var.tables

  name                        = "${var.prefix}${each.key}"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = each.value.hash
  range_key                   = try(each.value.range, null)
  deletion_protection_enabled = var.deletion_protection

  dynamic "attribute" {
    for_each = each.value.attrs

    content {
      name = attribute.key
      type = attribute.value
    }
  }

  dynamic "global_secondary_index" {
    for_each = try(each.value.gsis, {})

    content {
      name            = global_secondary_index.key
      hash_key        = global_secondary_index.value.hash
      range_key       = try(global_secondary_index.value.range, null)
      projection_type = "ALL"
    }
  }

  point_in_time_recovery {
    enabled = try(each.value.pitr, false)
  }

  dynamic "ttl" {
    for_each = try(each.value.ttl, null) != null ? [each.value.ttl] : []

    content {
      attribute_name = ttl.value
      enabled        = true
    }
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = try(each.value.cmk, false) ? var.kms_key_arn : null
  }

  tags = merge(var.tags, { Name = "${var.prefix}${each.key}", Table = each.key })
}

output "names" {
  value = { for k, t in aws_dynamodb_table.this : k => t.name }
}

output "arns" {
  value = { for k, t in aws_dynamodb_table.this : k => t.arn }
}
