# Arquitectura de EasyReserves

![Diagrama](arquitectura.svg)

```mermaid
flowchart LR
  U[Navegador<br/>módulos ES] -->|HTTPS| CF[CloudFront<br/>OAC + cabeceras + CSP]
  CF --> S3F[(S3 frontend<br/>privado)]
  CF -->|/medios/*| S3M[(S3 medios<br/>privado)]
  U -->|SignUp / login| COG[Cognito<br/>grupos + atributos]
  U -->|Bearer ID token| APIGW[API Gateway HTTP<br/>authorizer JWT]
  APIGW -->|alias live| L1[core] & L2[client] & L3[events] & L4[lodging] & L5[transport]
  L1 & L2 & L3 & L4 & L5 --> DDB[(DynamoDB<br/>16 tablas on-demand)]
  L1 & L2 & L3 -.KMS.-> DDB
  L1 & L2 & L3 & L4 & L5 --> SNS[SNS confirmaciones<br/>filtro recipient_id]
  EB[EventBridge diario] --> L1
  L1 & L2 & L3 & L4 & L5 -.-> CW[CloudWatch<br/>logs, EMF, alarmas, panel] --> ALERT[SNS alertas]
  GH[GitHub Actions<br/>OIDC] -.despliega.-> L1 & S3F
```

## Cómo viaja una petición
El navegador carga la app desde CloudFront, inicia sesión en Cognito y llama a API Gateway con el **ID token**. API Gateway valida el JWT
(emisor y audiencia) antes de invocar la Lambda del prefijo (`/core`, `/client`, `/events`, `/lodging`, `/transport`). La Lambda toma
**identidad, rol, `company_id` y `company_type` del token** (nunca del cuerpo), lee/escribe en DynamoDB y publica avisos en SNS.

## Decisiones clave
| Tema | Decisión | Por qué |
|---|---|---|
| Fuente única de verdad | `backend/shared/tables.json` y `permissions.json` | Terraform crea las tablas e IAM desde el mismo JSON que usan el backend y las pruebas: no pueden divergir. |
| Permisos mínimos verificables | `DynamoRepository` con modo `R`/`W`/`RW` y `scan` por servicio | Un acceso no permitido falla en pruebas (`AccessDenied`), no solo en producción. 27 pruebas parametrizadas de acceso denegado más las de modo R/W lo cubren. |
| Cupos | Escritura condicional `reserved <= capacity - q AND status = PUBLISHED` dentro de `TransactWriteItems` | DynamoDB no permite aritmética en la condición; la condición se calcula con el valor leído y se verifica en la escritura. Prueba de 6 hilos por el último cupo: gana 1. |
| Idempotencia | `id = sha256(cliente:Idempotency-Key)` + `attribute_not_exists(id)` | Reintento con la misma clave devuelve la misma reserva (200) sin duplicar cupos. |
| Dinero | `Decimal` + ISO 4217, importes como cadenas | Nunca `float`. Cada asiento conserva importe/moneda originales y la tasa del día de la operación. |
| Lambda | alias `live` + `ignore_changes` del código | El pipeline prueba la versión nueva y solo después mueve el alias. |
| Logs/métricas | una línea JSON por stdout; EMF para métricas | Los filtros de CloudWatch y EMF leen JSON puro (sin prefijos de logging). |

## Modelo de datos
16 tablas (ver `backend/shared/tables.json`): `users`, `customer_documents` (clave KMS propia), `events`, `promo_codes`, `bookings`, `links`,
`service_requests`, `accommodations`, `vehicles`, `drivers`, `ledger` (solo inserciones), `reviews`, `follows`, `favorites`, `audit_log`, `fx_rates`.

## Frontend
Módulos ES con una clase por vista. `main.js` carga con `import()` solo el módulo del rol. Sin estilos ni manejadores en línea
(la CSP de CloudFront los prohíbe): los eventos se delegan con `data-action`. Plantillas con **escape automático** (`html```). Token en `sessionStorage`.
