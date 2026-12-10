data "aws_caller_identity" "current" {}

locals {
  prefix = "er-${var.environment}"

  tags = merge(var.tags, {
    Project     = "EasyReserves"
    Environment = var.environment
    ManagedBy   = "terraform"
  })

  # Fuentes unicas compartidas con el backend y las pruebas.
  tables      = jsondecode(file("${path.root}/../backend/shared/tables.json"))
  permissions = jsondecode(file("${path.root}/../backend/shared/permissions.json"))

  # Agregar una Lambda es agregar una entrada a este mapa.
  services = {
    core      = { prefix = "/core", memory = 512, timeout = 20, cognito_admin = true, sns_subscribe = true }
    client    = { prefix = "/client", memory = 512, timeout = 20, cognito_admin = false, sns_subscribe = false }
    events    = { prefix = "/events", memory = 512, timeout = 20, cognito_admin = false, sns_subscribe = false, root_route = true }
    lodging   = { prefix = "/lodging", memory = 256, timeout = 15, cognito_admin = false, sns_subscribe = false }
    transport = { prefix = "/transport", memory = 256, timeout = 15, cognito_admin = false, sns_subscribe = false }
  }

  public_routes = concat(
    [for k, _ in local.services : { route = "GET /${k}/health", service = k }],
    [
      { route = "GET /core/profiles", service = "core" },
      { route = "GET /core/profiles/{uid}", service = "core" },
      { route = "GET /core/reviews", service = "core" },
      { route = "GET /events", service = "events" },
      { route = "GET /events/{event_id}", service = "events" },
    ],
  )

  # Sin estas rutas literales, GET /events/{event_id} (publica) atenderia /events/mine sin autenticar.
  authorized_literal_routes = [
    for p in ["mine", "dashboard", "export", "providers", "links"] : { route = "GET /events/${p}", service = "events" }
  ]

  frontend_bucket = "${local.prefix}-frontend-${data.aws_caller_identity.current.account_id}"
  media_bucket    = "${local.prefix}-media-${data.aws_caller_identity.current.account_id}"
}

module "kms" {
  source = "./modules/kms"
  name   = "${local.prefix}-documentos"
  tags   = local.tags
}

module "dynamodb" {
  source              = "./modules/dynamodb"
  prefix              = "${local.prefix}-"
  tables              = local.tables
  kms_key_arn         = module.kms.arn
  deletion_protection = var.deletion_protection
  tags                = local.tags
}

module "cognito" {
  source              = "./modules/cognito"
  prefix              = local.prefix
  deletion_protection = var.deletion_protection
  tags                = local.tags
}

module "sns" {
  source                = "./modules/sns"
  prefix                = local.prefix
  platform_admin_emails = var.platform_admin_emails
  alert_emails          = var.alert_emails
  tags                  = local.tags
}

module "cloudfront" {
  source               = "./modules/cloudfront"
  prefix               = local.prefix
  frontend_domain_name = module.s3_frontend.regional_domain_name
  media_domain_name    = module.s3_media.regional_domain_name
  geo_connect_origins  = var.geo_connect_origins
  tags                 = local.tags
}

module "s3_frontend" {
  source           = "./modules/s3_frontend"
  bucket_name      = local.frontend_bucket
  distribution_arn = module.cloudfront.distribution_arn
  force_destroy    = var.force_destroy_buckets
  tags             = local.tags
}

module "s3_media" {
  source           = "./modules/s3_media"
  bucket_name      = local.media_bucket
  distribution_arn = module.cloudfront.distribution_arn
  cors_origin      = "https://${module.cloudfront.domain_name}"
  force_destroy    = var.force_destroy_buckets
  tags             = local.tags
}

module "iam" {
  source           = "./modules/iam"
  prefix           = local.prefix
  services         = local.services
  permissions      = local.permissions
  table_arns       = module.dynamodb.arns
  sns_topic_arn    = module.sns.confirmations_arn
  user_pool_arn    = module.cognito.user_pool_arn
  media_bucket_arn = module.s3_media.bucket_arn
  docs_key_arn     = module.kms.arn
  tags             = local.tags
}

module "lambda" {
  source             = "./modules/lambda"
  prefix             = local.prefix
  services           = merge(local.services, { core = merge(local.services.core, { environment = { USER_POOL_ID = module.cognito.user_pool_id, MEDIA_BUCKET = module.s3_media.bucket_name } }) })
  role_arns          = module.iam.role_arns
  architecture       = var.lambda_architecture
  log_retention_days = var.log_retention_days
  tags               = local.tags

  environment = {
    TABLE_PREFIX    = "${local.prefix}-"
    SNS_TOPIC_ARN   = module.sns.confirmations_arn
    DOCS_KMS_KEY_ID = module.kms.key_id
  }
}

module "api_gateway" {
  source                    = "./modules/api_gateway"
  prefix                    = local.prefix
  services                  = local.services
  function_names            = module.lambda.function_names
  alias_name                = module.lambda.alias_name
  alias_invoke_arns         = module.lambda.alias_invoke_arns
  cors_origin               = "https://${module.cloudfront.domain_name}"
  user_pool_id              = module.cognito.user_pool_id
  client_id                 = module.cognito.client_id
  public_routes             = local.public_routes
  authorized_literal_routes = local.authorized_literal_routes
  throttle_rate_limit       = var.api_throttle_rate_limit
  throttle_burst_limit      = var.api_throttle_burst_limit
  log_retention_days        = var.log_retention_days
  tags                      = local.tags
}

module "eventbridge" {
  source               = "./modules/eventbridge"
  prefix               = local.prefix
  schedule             = var.fx_schedule
  target_function_name = module.lambda.function_names["core"]
  target_alias_arn     = module.lambda.alias_arns["core"]
  alias_name           = module.lambda.alias_name
  tags                 = local.tags
}

module "cloudwatch" {
  source            = "./modules/cloudwatch"
  prefix            = local.prefix
  function_names    = module.lambda.function_names
  function_timeouts = { for k, v in local.services : k => v.timeout }
  log_group_names   = module.lambda.log_group_names
  api_id            = module.api_gateway.api_id
  alerts_topic_arn  = module.sns.alerts_arn
  critical_tables   = { for t in ["events", "bookings", "ledger", "users"] : t => module.dynamodb.names[t] }
  tags              = local.tags
}

# Terraform publica los datos de conexion; el pipeline de la aplicacion los lee y genera config.js,
# de modo que ambos pipelines quedan desacoplados.
locals {
  ssm_parameters = {
    api_url           = module.api_gateway.url
    user_pool_id      = module.cognito.user_pool_id
    client_id         = module.cognito.client_id
    region            = var.region
    frontend_bucket   = module.s3_frontend.bucket_name
    media_bucket      = module.s3_media.bucket_name
    distribution_id   = module.cloudfront.distribution_id
    cloudfront_domain = module.cloudfront.domain_name
    alerts_topic_arn  = module.sns.alerts_arn
    lambda_alias      = module.lambda.alias_name
  }
}

resource "aws_ssm_parameter" "app" {
  for_each = local.ssm_parameters

  name  = "/easyreserves/${var.environment}/${each.key}"
  type  = "String"
  value = each.value
  tags  = local.tags
}
