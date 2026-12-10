# EasyReserves

Plataforma serverless para descubrir y reservar actividades al aire libre: cuentas, eventos, reservas con lista de espera,
paquete integral (evento + hospedaje + transporte), vinculaciones, contabilidad multimoneda, reseñas, comunidad y auditoría.
Corre en AWS (Lambda, API Gateway, DynamoDB, Cognito, SNS, S3 + CloudFront) y se despliega con **Terraform** y **GitHub Actions** (OIDC, sin llaves).

> Diseño completo: `EasyReserves_Documentacion_Tecnica.pdf`. Trazabilidad requisito → código → prueba y desviaciones: [`docs/CUMPLIMIENTO.md`](docs/CUMPLIMIENTO.md).
> Arquitectura y decisiones: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Guion de presentación: [`docs/PRESENTACION.md`](docs/PRESENTACION.md).

## Estructura

```
bootstrap/        bucket de estado (S3), proveedor OIDC y 3 roles de GitHub (se aplica una vez, estado local)
infrastructure/   Terraform: 12 módulos (dynamodb, kms, iam, lambda, api_gateway, cognito, sns, s3_frontend, s3_media,
                  cloudfront, eventbridge, cloudwatch), mapas + for_each, tags con merge
backend/          Python 3.12 (FastAPI + Mangum): shared/ core/ client/ events/ lodging/ transport/ tests/ local.py
  shared/tables.json       16 tablas  ┐ fuente única: la leen Terraform, el backend y las pruebas
  shared/permissions.json  matriz R/W ┘
frontend/         módulos ES con clases (sin compilación): shared/ client/ events/ lodging/ transport/ tests/
scripts/          empaquetado arm64, servicios cambiados, config.js desde SSM, pruebas de humo, aviso de fallos
.github/workflows validate, deploy-infra, deploy-backend, deploy-frontend
docs/             ARCHITECTURE, CUMPLIMIENTO, PRESENTACION, diagrama
```

## Desarrollo local (sin AWS)

```bash
pip install -r backend/requirements-dev.txt
cd frontend && npm ci && cd ..
cd backend && python local.py        # http://127.0.0.1:8000  (backend completo sobre moto + frontend)
```

`AUTH_MODE=local` simula Cognito; el código de verificación es `123456`. La Lambda **se niega a arrancar** si `AUTH_MODE=local` está activo dentro de AWS.

## Pruebas

```bash
cd backend  && pytest --cov=shared --cov=core --cov=client --cov=events --cov=lodging --cov=transport   # 149 pruebas, ~92 % de cobertura
cd frontend && npm run check && npm test       # sintaxis/CSP + unitarias + integración (vistas reales contra el backend local)
cd frontend && npx playwright install chromium && npm run test:e2e    # E2E en navegador (solo en CI o en tu máquina)
```

## Despliegue (guía)

1. **Requisitos:** cuenta AWS con credenciales de administrador, AWS CLI, Terraform ≥ 1.11, repositorio de GitHub.
2. **Bootstrap (una vez):**
   ```bash
   cd bootstrap
   terraform init
   terraform apply -var="github_repo=ORG/REPO" -var="region=us-east-1"
   terraform output github_variables
   ```
3. **Variables de GitHub** (Settings → Secrets and variables → Actions → *Variables*): `AWS_REGION`, `TF_STATE_BUCKET`, `AWS_ROLE_PLAN`,
   `AWS_ROLE_INFRA`, `AWS_ROLE_APP`, `TF_ENVIRONMENT` (opcional, `prod`), `TF_PLATFORM_ADMIN_EMAILS` y `TF_ALERT_EMAILS` (listas JSON: `["a@x.com"]`).
   Crea además el **entorno protegido** `prod` (con aprobadores) para el `apply`.
4. **Infraestructura:** push a `main` o ejecución manual de `deploy-infra` (crea tablas, Cognito, SNS, S3, CloudFront, API y Lambdas con código de marcador).
5. **Aplicación:** `deploy-backend` y `deploy-frontend` (o un push que toque `backend/` y `frontend/`).
6. **Confirmar correos:** acepta los enlaces de SNS en los correos de administradores y de alertas.
7. **Verificar:** abre el dominio de CloudFront, registra un cliente y una empresa, crea un evento, reserva y comprueba el aviso por correo.
8. **Reversión:** backend → mueve el alias `live` a la versión anterior (`aws lambda update-alias`); infraestructura → revierte el commit y aplica; frontend → vuelve a ejecutar el workflow del commit anterior.
9. **Destrucción:** desactiva `deletion_protection`, vacía los buckets, `terraform destroy` en `infrastructure/` y por último en `bootstrap/`.

## Alcance

Las cifras son **reportes operativos**, no contabilidad fiscal certificada, y no hay pasarela de pagos. Las equivalencias de moneda son informativas.
Fuera de alcance: SES con correos de marca, dominio propio y WAF, SMS.
