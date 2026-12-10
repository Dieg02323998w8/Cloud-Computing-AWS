variable "github_repo" {
  description = "Repositorio de GitHub con formato ORG/REPO. Restringe todos los roles OIDC."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repo))
    error_message = "github_repo debe tener el formato ORG/REPO."
  }
}

variable "region" {
  description = "Region de AWS."
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Entorno. Define el prefijo er-<entorno> y el entorno protegido de GitHub."
  type        = string
  default     = "prod"
}

variable "github_environment" {
  description = "Entorno protegido de GitHub Actions desde el que corre el apply de infraestructura."
  type        = string
  default     = "prod"
}

variable "state_bucket_name" {
  description = "Nombre del bucket de estado. Si es null se usa er-tfstate-<cuenta>-<region>."
  type        = string
  default     = null
}

variable "tags" {
  type    = map(string)
  default = {}
}
