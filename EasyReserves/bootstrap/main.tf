data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  account_id  = data.aws_caller_identity.current.account_id
  partition   = data.aws_partition.current.partition
  prefix      = "er-${var.environment}"
  bucket_name = coalesce(var.state_bucket_name, "er-tfstate-${local.account_id}-${var.region}")
  repo        = var.github_repo
  state_key   = "easyreserves/${var.environment}/terraform.tfstate"
}

# ---------------------------------------------------------------------------
# Bucket del estado de Terraform (versionado, cifrado y sin acceso publico).
# El bloqueo usa el candado nativo de S3 (use_lockfile), sin tabla DynamoDB.
# ---------------------------------------------------------------------------
resource "aws_s3_bucket" "state" {
  bucket = local.bucket_name
  tags   = merge(var.tags, { Name = local.bucket_name })

  lifecycle {
    prevent_destroy = false
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    id     = "expirar-versiones-antiguas"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 90
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "state_bucket" {
  statement {
    sid       = "SoloTLS"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket     = aws_s3_bucket.state.id
  policy     = data.aws_iam_policy_document.state_bucket.json
  depends_on = [aws_s3_bucket_public_access_block.state]
}

# ---------------------------------------------------------------------------
# Proveedor OIDC de GitHub: los workflows usan credenciales temporales, no llaves.
# ---------------------------------------------------------------------------
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  thumbprint_list = [
    "6938fd4d98bab03faadb97b34396831e3780aea1",
    "1c58a3a8518e8759bf075b76b750d4f2df264fcd",
  ]
  tags = var.tags
}

locals {
  oidc_arn = aws_iam_openid_connect_provider.github.arn

  # Cada rol solo lo puede asumir el repositorio indicado y desde el contexto indicado.
  roles = {
    plan = {
      description = "Solo lectura: plan de Terraform en pull requests."
      subjects    = ["repo:${local.repo}:pull_request"]
    }
    infra = {
      description = "Aplica Terraform en main desde el entorno protegido."
      subjects    = ["repo:${local.repo}:environment:${var.github_environment}"]
    }
    app = {
      description = "Despliega la aplicacion: Lambda, S3 del frontend, CloudFront y alertas."
      subjects    = ["repo:${local.repo}:ref:refs/heads/main"]
    }
  }
}

data "aws_iam_policy_document" "assume" {
  for_each = local.roles

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [local.oidc_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = each.value.subjects
    }
  }
}

resource "aws_iam_role" "github" {
  for_each = local.roles

  name                 = "${local.prefix}-github-${each.key}"
  description          = each.value.description
  assume_role_policy   = data.aws_iam_policy_document.assume[each.key].json
  max_session_duration = 3600
  tags                 = var.tags
}

# --- plan: solo lectura + lectura del estado + candado -----------------------------------
resource "aws_iam_role_policy_attachment" "plan_readonly" {
  role       = aws_iam_role.github["plan"].name
  policy_arn = "arn:${local.partition}:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan" {
  statement {
    sid       = "LeerEstado"
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]
  }

  statement {
    sid       = "CandadoNativo"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/*.tflock"]
  }
}

resource "aws_iam_role_policy" "plan" {
  name   = "estado-y-candado"
  role   = aws_iam_role.github["plan"].id
  policy = data.aws_iam_policy_document.plan.json
}

# --- infra: permisos amplios pero acotados al prefijo er- ---------------------------------
data "aws_iam_policy_document" "infra" {
  statement {
    sid       = "Estado"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]
  }

  statement {
    sid       = "DynamoDB"
    actions   = ["dynamodb:*"]
    resources = ["arn:${local.partition}:dynamodb:*:${local.account_id}:table/er-*"]
  }

  statement {
    sid       = "DynamoDBLista"
    actions   = ["dynamodb:ListTables", "dynamodb:DescribeLimits", "dynamodb:ListTagsOfResource"]
    resources = ["*"]
  }

  statement {
    sid       = "Lambda"
    actions   = ["lambda:*"]
    resources = ["arn:${local.partition}:lambda:*:${local.account_id}:function:er-*"]
  }

  statement {
    sid       = "ApiGateway"
    actions   = ["apigateway:*"]
    resources = ["arn:${local.partition}:apigateway:*::/*"]
  }

  statement {
    sid       = "Cognito"
    actions   = ["cognito-idp:*"]
    resources = ["arn:${local.partition}:cognito-idp:*:${local.account_id}:userpool/*"]
  }

  statement {
    sid       = "CognitoCrear"
    actions   = ["cognito-idp:CreateUserPool", "cognito-idp:ListUserPools", "cognito-idp:DescribeUserPool"]
    resources = ["*"]
  }

  statement {
    sid       = "SNS"
    actions   = ["sns:*"]
    resources = ["arn:${local.partition}:sns:*:${local.account_id}:er-*"]
  }

  statement {
    sid       = "S3Proyecto"
    actions   = ["s3:*"]
    resources = ["arn:${local.partition}:s3:::er-*-frontend-*", "arn:${local.partition}:s3:::er-*-frontend-*/*", "arn:${local.partition}:s3:::er-*-media-*", "arn:${local.partition}:s3:::er-*-media-*/*"]
  }

  statement {
    sid       = "CloudFront"
    actions   = ["cloudfront:*"]
    resources = ["*"]
  }

  statement {
    sid       = "CloudWatch"
    actions   = ["cloudwatch:*"]
    resources = ["*"]
  }

  statement {
    sid     = "Logs"
    actions = ["logs:*"]
    resources = [
      "arn:${local.partition}:logs:*:${local.account_id}:log-group:/aws/lambda/er-*",
      "arn:${local.partition}:logs:*:${local.account_id}:log-group:/aws/lambda/er-*:*",
      "arn:${local.partition}:logs:*:${local.account_id}:log-group:/aws/apigateway/er-*",
      "arn:${local.partition}:logs:*:${local.account_id}:log-group:/aws/apigateway/er-*:*",
    ]
  }

  statement {
    sid       = "LogsLista"
    actions   = ["logs:DescribeLogGroups", "logs:ListTagsForResource", "logs:TagResource"]
    resources = ["*"]
  }

  statement {
    sid       = "EventBridge"
    actions   = ["events:*"]
    resources = ["arn:${local.partition}:events:*:${local.account_id}:rule/er-*"]
  }

  statement {
    sid       = "KMS"
    actions   = ["kms:*"]
    resources = ["*"]
  }

  statement {
    sid       = "SSM"
    actions   = ["ssm:*"]
    resources = ["arn:${local.partition}:ssm:*:${local.account_id}:parameter/easyreserves/*"]
  }

  statement {
    sid       = "SSMLista"
    actions   = ["ssm:DescribeParameters"]
    resources = ["*"]
  }

  statement {
    sid = "IAMRolesDelProyecto"
    actions = [
      "iam:CreateRole", "iam:DeleteRole", "iam:GetRole", "iam:UpdateRole", "iam:TagRole", "iam:UntagRole",
      "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:GetRolePolicy", "iam:ListRolePolicies",
      "iam:ListAttachedRolePolicies", "iam:ListInstanceProfilesForRole", "iam:UpdateAssumeRolePolicy",
    ]
    resources = ["arn:${local.partition}:iam::${local.account_id}:role/er-${var.environment}-*"]
  }

  statement {
    sid       = "PassRoleSoloALambda"
    actions   = ["iam:PassRole"]
    resources = ["arn:${local.partition}:iam::${local.account_id}:role/er-${var.environment}-*"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["lambda.amazonaws.com"]
    }
  }

  statement {
    sid       = "Identidad"
    actions   = ["sts:GetCallerIdentity", "tag:GetResources"]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "infra" {
  name   = "infraestructura-er"
  role   = aws_iam_role.github["infra"].id
  policy = data.aws_iam_policy_document.infra.json
}

# --- app: solo actualiza Lambda, S3 del frontend, CloudFront y publica alertas -----------------------
data "aws_iam_policy_document" "app" {
  statement {
    sid = "DesplegarLambda"
    actions = [
      "lambda:UpdateFunctionCode", "lambda:PublishVersion", "lambda:UpdateAlias", "lambda:GetAlias",
      "lambda:GetFunction", "lambda:GetFunctionConfiguration", "lambda:InvokeFunction",
    ]
    resources = ["arn:${local.partition}:lambda:*:${local.account_id}:function:er-*"]
  }

  statement {
    sid       = "PublicarFrontend"
    actions   = ["s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:${local.partition}:s3:::er-*-frontend-*", "arn:${local.partition}:s3:::er-*-frontend-*/*"]
  }

  statement {
    sid       = "InvalidarCache"
    actions   = ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"]
    resources = ["arn:${local.partition}:cloudfront::${local.account_id}:distribution/*"]
  }

  statement {
    sid       = "LeerParametros"
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = ["arn:${local.partition}:ssm:*:${local.account_id}:parameter/easyreserves/${var.environment}/*"]
  }

  statement {
    sid       = "AvisarFallos"
    actions   = ["sns:Publish"]
    resources = ["arn:${local.partition}:sns:*:${local.account_id}:${local.prefix}-alertas"]
  }
}

resource "aws_iam_role_policy" "app" {
  name   = "aplicacion-er"
  role   = aws_iam_role.github["app"].id
  policy = data.aws_iam_policy_document.app.json
}
