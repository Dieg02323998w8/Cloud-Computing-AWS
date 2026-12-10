# Configuracion parcial: bucket, clave y region se pasan con -backend-config en terraform init.
#   terraform init \
#     -backend-config="bucket=$TF_STATE_BUCKET" \
#     -backend-config="key=easyreserves/prod/terraform.tfstate" \
#     -backend-config="region=$AWS_REGION" \
#     -backend-config="use_lockfile=true"
# El bucket lo crea bootstrap/ (un backend no puede crear el bucket de su propio estado).
terraform {
  backend "s3" {
    encrypt = true
  }
}
