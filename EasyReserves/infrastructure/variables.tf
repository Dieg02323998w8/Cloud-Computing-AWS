variable "region" {
  description = "Region de AWS."
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Nombre del entorno. Define los prefijos er-<entorno>-<recurso>."
  type        = string
  default     = "prod"
}

variable "platform_admin_emails" {
  description = "Correos de administradores de plataforma (copia de cada reserva, filtro ADMIN)."
  type        = list(string)
  default     = []
}

variable "alert_emails" {
  description = "Correos del equipo tecnico (alarmas y fallos de pipeline)."
  type        = list(string)
  default     = []
}

variable "deletion_protection" {
  description = "Proteccion contra borrado de tablas y del user pool. Mantener true en produccion."
  type        = bool
  default     = true
}

variable "force_destroy_buckets" {
  description = "Permite destruir buckets con objetos (solo para entornos de prueba)."
  type        = bool
  default     = false
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "lambda_architecture" {
  description = "arm64 (menor costo). El empaquetado debe compilar dependencias para esta arquitectura."
  type        = string
  default     = "arm64"
}

variable "api_throttle_rate_limit" {
  type    = number
  default = 50
}

variable "api_throttle_burst_limit" {
  type    = number
  default = 100
}

variable "fx_schedule" {
  description = "Cron (UTC) de la actualizacion diaria de tasas de cambio."
  type        = string
  default     = "cron(0 6 * * ? *)"
}

variable "geo_connect_origins" {
  description = "Origenes publicos del catalogo geografico permitidos por la CSP."
  type        = list(string)
  default     = ["https://api.placedb.org", "https://raw.githubusercontent.com"]
}

variable "tags" {
  type    = map(string)
  default = {}
}
