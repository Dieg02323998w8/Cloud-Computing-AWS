terraform {
  required_version = ">= 1.11.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

# El bootstrap usa estado LOCAL a proposito: no puede guardar su propio estado en un
# bucket que todavia no existe. Se aplica una sola vez con credenciales de administrador.
provider "aws" {
  region = var.region

  default_tags {
    tags = merge(var.tags, { Project = "EasyReserves", ManagedBy = "terraform-bootstrap" })
  }
}
