<div align="center">

# 🏔️ EasyReserves

**Plataforma Serverless para Descubrir, Gestionar y Reservar Actividades al Aire Libre**

[![AWS](https://img.shields.io/badge/AWS-Serverless-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)](https://aws.amazon.com/)
[![Terraform](https://img.shields.io/badge/Terraform-%3E%3D1.11-7B42BC?style=for-the-badge&logo=terraform&logoColor=white)](https://www.terraform.io/)
[![Python](https://img.shields.io/badge/Python-3.12%20arm64-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Mangum-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![JavaScript](https://img.shields.io/badge/Frontend-ES6%20Modules-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)](https://developer.mozilla.org/)
[![GitHub Actions](https://img.shields.io/badge/CI%2FCD-OIDC%20Zero%20Secrets-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/features/actions)

*Eventos · Paquetes Integrales (Hospedaje & Transporte) · Contabilidad Inmutable · Lista de Espera Automática*

[Arquitectura](#-arquitectura) •
[Características](#-características-principales) •
[Estructura](#-estructura-del-repositorio) •
[Desarrollo Local](#-desarrollo-y-pruebas-locales) •
[Despliegue AWS](#-despliegue-en-aws) •
[CI/CD](#-pipelines-de-cicd)

</div>

---

## 🎯 Descripción General

**EasyReserves** es una solución *cloud-native* diseñada bajo principios de **alta concurrencia**, **privilegios mínimos** y **cero servidores que administrar**. Permite a clientes explorar y reservar experiencias al aire libre —de forma individual o en paquetes integrales con alojamiento y transporte—, mientras ofrece a empresas organizadoras y proveedores herramientas completas de gestión operativa, vinculaciones por zona geográfica y libro contable multimoneda.

---

## 🏛️ Arquitectura

<div align="center">
  <img src="docs/arquitectura.svg" alt="Diagrama de Arquitectura Serverless EasyReserves en AWS" width="100%" />
</div>

Consulta el documento completo de diseño en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Stack Tecnológico por Capa

| Capa | Servicio AWS / Tecnología | Responsabilidad Clave |
| :--- | :--- | :--- |
| **Frontend** | `S3` + `CloudFront (OAC)` | Aplicación SPA modular en ES6 (`<script type="module">`) cargada dinámicamente por rol y bucket privado `/medios/*` con URLs prefirmadas. |
| **Identidad** | `Amazon Cognito` | Registro, verificación de correo, recuperación de clave y grupos (`CLIENT`, `COMPANY_OWNER`, `COMPANY_ADMIN`, `PLATFORM_ADMIN`). |
| **API Edge** | `API Gateway HTTP API` | Validación JWT nativa, *throttling*, CORS estricto hacia CloudFront y enrutamiento por prefijo. |
| **Cómputo** | `AWS Lambda` (`Python 3.12` / `arm64`) | 5 microservicios desacoplados con **FastAPI + Mangum** y roles IAM individuales de privilegios mínimos. |
| **Datos** | `DynamoDB` + `AWS KMS` | 16 tablas `PAY_PER_REQUEST`, índices GSI, `PITR` en tablas críticas, `TTL` y cifrado con clave propia (`CMK`) para documentos personales. |
| **Mensajería** | `Amazon SNS` + `EventBridge` | Topic único de confirmaciones con políticas de filtro (`recipient_id`), topic de alertas técnicas y cron diario de tasas de cambio. |
| **Observabilidad** | `Amazon CloudWatch` | Logs estructurados en JSON (retención 30 días), métricas personalizadas EMF y alarmas conectadas al equipo técnico. |

---

## ✨ Características Principales

* 🔒 **Concurrencia e Idempotencia Garantizadas:** las reservas ejecutan transacciones en DynamoDB con expresiones condicionales (`reserved + q <= capacity`) y cabecera `Idempotency-Key`, evitando sobrecupos o duplicados ante reintentos.
* ⏳ **Lista de Espera Inteligente (`WAITLIST`):** ingreso automático cuando se agotan los cupos y promoción ordenada al liberarse lugares (por cancelación o ampliación de aforo), omitiendo solicitudes que no caben sin hacerles perder su turno.
* 🎟️ **Polimorfismo de Planes y Códigos Exactos:** reglas de validación y descuento por modalidad (`Individual` `0 %`, `Pareja` exacto 2 / `5 %`, `Familiar` $\ge 3$ / `10 %`, `Escolar` $\ge 20$ / `20 %`, máximo `300` asistentes) combinables con códigos promocionales sensibles a mayúsculas y símbolos hasta un tope del `100 %`.
* 🧳 **Paquetes Integrales Multicurrency:** combina evento, alojamiento y transporte calculando vehículos requeridos como $\lceil \text{participantes} / \text{capacidad} \rceil$, congelando la tasa de cambio vigente en la instantánea de la operación.
* 📒 **Contabilidad Inmutable (`Ledger`):** libro por empresa en moneda base con asientos de solo inserción; las cancelaciones registran asientos de reverso (`CANCELLATION`) y permiten exportación CSV con BOM UTF-8.
* 🤝 **Vinculaciones Geográficas:** solo proveedores verificados en la misma ciudad y zona (`city_zone`) pueden vincularse a un evento y ofrecer sus servicios en paquetes integrales.

---

## 📁 Estructura del Repositorio

```text
EasyReserves/
├── 🚀 bootstrap/                  # Terraform inicial (estado local): bucket S3 de estado, OIDC y roles IAM
├── 🏗️ infrastructure/             # Infraestructura principal en AWS (Terraform >= 1.11)
│   ├── modules/                   # Módulos reutilizables con for_each (dynamodb, kms, iam, lambda,
│   │                              # api_gateway, cognito, sns, s3_frontend, s3_media, cloudfront, eventbridge, cloudwatch)
│   ├── main.tf                    # Orquestación de módulos y parámetros SSM
│   ├── backend.tf                 # Configuración parcial del estado remoto en S3
│   └── terraform.tfvars.example   # Plantilla de variables del entorno
├── ⚙️ backend/                    # Microservicios FastAPI + Mangum (Python 3.12)
│   ├── shared/                    # Repositorios DynamoDB, permisos, Money (Decimal), Pricing, FX, Accounting, Auth
│   ├── core/                      # Cuentas, perfiles, comunidad, reseñas, contabilidad, auditoría, medios y FX
│   ├── client/                    # Inicio, recomendaciones, favoritos, cotizaciones, reservas, historial y tiquetes
│   ├── events/                    # Catálogo, gestión de eventos, códigos promocionales, asistentes y vinculaciones
│   ├── lodging/                   # Alojamientos, vinculaciones recibidas y solicitudes de hospedaje
│   ├── transport/                 # Vehículos, conductores, vinculaciones recibidas y solicitudes de transporte
│   ├── tests/                     # Suite completa con pytest + moto (seguridad, concurrencia, reglas e IaC estático)
│   └── local.py                   # Puerta de enlace local en memoria para desarrollo y pruebas E2E
├── 🎨 frontend/                   # Aplicación web modular (ES Modules + clases por vista)
│   ├── shared/                    # ApiClient, AuthService, Router, BaseView, Formatter y vistas de empresa
│   ├── client/                    # Vistas del rol cliente
│   ├── events/                    # Vistas de empresa de eventos
│   ├── lodging/                   # Vistas de empresa de hospedaje
│   ├── transport/                 # Vistas de empresa de transporte
│   └── tests/                     # Pruebas unitarias, de flujo e integración E2E con Playwright
├── 🛠️ scripts/                    # Empaquetado arm64, detección de cambios, smoke tests y alertas de fallo
├── 📚 docs/                       # Documentación de arquitectura, cumplimiento y diagrama SVG
└── 🔄 .github/workflows/          # Pipelines CI/CD (validate, deploy-infra, deploy-backend, deploy-frontend)
```

---

## 💻 Desarrollo y Pruebas Locales

Todo el ecosistema puede ejecutarse y probarse sin conexión a AWS ni credenciales reales utilizando **moto** en memoria y `AUTH_MODE=local`.

### 1. Backend (`pytest` + `moto`)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# Validar compilación y ejecutar toda la suite de pruebas
python -m compileall .
pytest
```

### 2. Servidor Local y Frontend (`Playwright`)

```bash
# Terminal 1: levantar el gateway local en memoria
cd backend
AUTH_MODE=local python local.py

# Terminal 2: validar sintaxis y correr pruebas de frontend
cd frontend
npm ci
node scripts/check-syntax.mjs
npm test
```

> **💡 Nota:** Los módulos ES nativos del navegador (`<script type="module">`) requieren servirse sobre HTTP/HTTPS y no cargan directamente desde `file://`.

---

## ☁️ Despliegue en AWS

### Paso 1 · Bootstrap Inicial (una sola vez)

Crea el bucket S3 para el estado remoto de Terraform (con versionado, cifrado y candado nativo `use_lockfile`), el proveedor OIDC de GitHub y los roles IAM (`plan`, `infra`, `app`):

```bash
cd bootstrap
terraform init
terraform apply \
  -var="github_repo=TU_ORG/TU_REPO" \
  -var="region=us-east-1"
```

### Paso 2 · Variables del Repositorio en GitHub

Configura las siguientes variables en **Settings → Secrets and variables → Actions → Variables**:

| Variable | Descripción | Ejemplo |
| :--- | :--- | :--- |
| `AWS_REGION` | Región de despliegue en AWS | `us-east-1` |
| `TF_STATE_BUCKET` | Bucket S3 creado por el módulo `bootstrap` | `er-tfstate-123456789` |
| `AWS_ROLE_PLAN` | ARN del rol OIDC de solo lectura (Pull Requests) | `arn:aws:iam::...:role/er-gh-plan` |
| `AWS_ROLE_INFRA` | ARN del rol OIDC para aplicar Terraform (`main`) | `arn:aws:iam::...:role/er-gh-infra` |
| `AWS_ROLE_APP` | ARN del rol OIDC para desplegar Lambdas, S3 y CloudFront | `arn:aws:iam::...:role/er-gh-app` |
| `TF_VAR_admin_emails` | Correos JSON de administradores de plataforma (`ADMIN`) | `["admin@dominio.com"]` |
| `TF_VAR_alert_emails` | Correos JSON del equipo técnico para alarmas | `["devops@dominio.com"]` |

### Paso 3 · Despliegue de Infraestructura y Aplicación

1. **Infraestructura:** haz push a `main` tocando `infrastructure/**` o ejecuta manualmente **`deploy-infra`**. Esto crea las 16 tablas DynamoDB, Cognito, API Gateway, SNS, CloudFront, S3, EventBridge, CloudWatch, las 5 Lambdas con código marcador y escribe la configuración en AWS SSM.
2. **Aplicación:** ejecuta **`deploy-backend`** y **`deploy-frontend`** (o haz push a `main` en `backend/**` y `frontend/**`). El despliegue del frontend lee AWS SSM para generar `frontend/shared/config.js` automáticamente.
3. **Confirmación de SNS:** abre los correos enviados por **AWS Notifications** a las cuentas de administradores y alertas y haz clic en **Confirm subscription**.

<details>
<summary><strong>🧹 Destrucción / Limpieza de Recursos</strong></summary>

1. Desactiva `deletion_protection` en las tablas DynamoDB (`deletion_protection = false` y `terraform apply` en `infrastructure/`).
2. Vacía los buckets S3 de frontend, medios y estado remoto.
3. Ejecuta `terraform destroy` primero en `infrastructure/` y finalmente en `bootstrap/`.

</details>

---

## 🔄 Pipelines de CI/CD

| Workflow | Disparador | Flujo Automatizado |
| :--- | :--- | :--- |
| **`validate.yml`** | Pull Request y Push | Ejecuta `compileall` + `pytest` en backend, validación de sintaxis/E2E en frontend y `terraform fmt -check` + `validate`. |
| **`deploy-infra.yml`** | PR / Push (`infrastructure/**`) | Ejecuta `terraform plan` en PR (con resumen comentado) y `terraform apply` en `main` mediante OIDC. |
| **`deploy-backend.yml`** | Push (`backend/**`) | Detecta servicios afectados, empaqueta dependencias para `arm64`, actualiza código Lambda, corre humo y mueve el alias `live`. |
| **`deploy-frontend.yml`** | Push (`frontend/**`) | Genera `config.js` desde SSM, sincroniza archivos a S3 (`index.html` sin caché), invalida CloudFront y verifica disponibilidad. |

> 🚨 **Alertas automáticas:** si cualquier workflow falla, un paso final con `if: failure()` publica los detalles del fallo (workflow, rama, commit y enlace) en el topic SNS de alertas técnicas.

---

## 🛡️ Observabilidad y Seguridad

* **Zero Long-Lived Secrets:** autenticación exclusiva mediante GitHub OIDC con roles IAM acotados por repositorio y entorno.
* **Aislamiento Estricto por Servicio:** cada Lambda posee un rol IAM generado desde `backend/shared/permissions.json`. Además, `AUTH_MODE=local` impide el arranque si detecta ejecución dentro de AWS Lambda.
* **Cifrado y Privacidad:** documentos personales cifrados con KMS (`customer_documents`), perfiles públicos filtrados sin datos sensibles y logs JSON sanitizados sin PII ni tokens.
* **Métricas EMF y Alarmas:** seguimiento en tiempo real de `BookingsCreated`, `BookingsFailed`, `WaitlistAdded`, `WaitlistPromoted`, `NotificationFailures` y `FxRefreshFailures`.

---

## 📌 Limitaciones y Alcance

* **Pasarela de pagos:** los importes y el libro contable (`ledger`) representan registros operativos; no se integra procesamiento bancario ni facturación electrónica certificada.
* **Correo transaccional:** las notificaciones usan Amazon SNS (requieren confirmación previa de suscripción); para correos HTML con dominio propio se recomienda integrar Amazon SES en futuras versiones.
* **Tasas de cambio:** consultadas diariamente desde una API pública gratuita; las equivalencias mostradas al cliente son informativas y cada operación congela la tasa vigente en su instantánea.
