# Cumplimiento del diseño (PDF) y estado de verificación

Leyenda: ✅ implementado **y verificado por pruebas ejecutadas** · 🟡 implementado, verificado solo por análisis estático/lectura · ⛔ no verificado en este entorno.

## 1. Qué se ejecutó de verdad

| Verificación | Resultado |
|---|---|
| `pytest` (backend, moto: DynamoDB, SNS, Cognito, KMS, S3) | **149 pruebas en verde**, cobertura ~92 % |
| Frontend: sintaxis + CSP/identificadores (`npm run check`) | 38 módulos, 0 problemas |
| Frontend: unitarias (escape HTML, Router, ApiClient, AuthService/Cognito, Toast) | 6 en verde |
| Frontend: integración — las vistas reales (clases) contra el backend completo en moto | 2 flujos en verde (12/12 repeticiones) |
| `tofu fmt -check -recursive` (infrastructure y bootstrap) | sin diferencias (valida la sintaxis HCL) |
| Verificador estático de Terraform (`tests/test_terraform_static.py`, 18 comprobaciones) | variables requeridas, argumentos desconocidos, salidas y referencias entre módulos |
| Empaquetado `scripts/package_lambda.sh core` | zip arm64 con `pydantic_core` aarch64 (3,1 MB) |

## 2. Lo que NO se pudo verificar aquí (hazlo antes de confiar en producción)

- ⛔ **`terraform validate` / `plan` / `apply`**: el registro de proveedores no es accesible desde este entorno y no hay cuenta AWS. El verificador estático y `fmt` reducen el riesgo, pero **el primer `plan` real puede pedir ajustes** (nombres de atributos del proveedor, límites de CloudWatch, políticas IAM).
- ⛔ **E2E con navegador (Playwright)**: los specs están escritos (`frontend/tests/e2e/`) pero no se ejecutaron (Chromium no se puede instalar aquí). Las pruebas de integración con jsdom cubren la lógica de las vistas, no el render/CSS real ni la CSP.
- ⛔ **Cognito/API Gateway/SNS/KMS reales**: se probaron contra moto. Quedan por confirmar en AWS: claims del authorizer (`cognito:groups`), entrega de correos SNS, `Subscribe` con filtro en cuentas con cuotas bajas, y que el ID token lleve `custom:company_*` tras renovar.
- ⛔ **Arranque en frío, rendimiento y costos** de Lambda arm64; la importación real del paquete en arm64 (solo se comprobó su contenido).
- ⛔ **El catálogo geográfico público** (`api.placedb.org`): sin red aquí se probó la captura manual de respaldo.
- ⛔ **Workflows de GitHub Actions**: sintaxis YAML leída y los scripts probados localmente, pero no ejecutados en GitHub. Las versiones de las acciones están fijadas por etiqueta; verifica que existan.

## 3. Desviaciones deliberadas respecto al PDF (y por qué)

| # | PDF | Implementación | Motivo |
|---|---|---|---|
| 1 | Matriz 4.5: `client` solo **lee** `promo_codes` | `client` tiene **RW** | El flujo F2 paso 6 exige actualizar el uso del código dentro de la transacción de reserva; con solo lectura sería imposible. |
| 2 | F5: aceptar crea **dos** asientos | Crea **tres**: ingreso del proveedor, gasto del organizador y **cobro al cliente (valor rebajado)** | La sección 8 (Contabilidad) exige registrar ambos valores en el organizador; así queda en un solo lugar. Rechazar sigue sin crear asientos. |
| 3 | F5: gasto "convertido a la moneda del evento" | Convertido a la **moneda base del organizador** | La sección 8 dice que el paquete se calcula en la moneda base y el libro es por empresa en su moneda base. |
| 4 | Dashboards de proveedor con "movimientos" | Solo solicitudes y vinculaciones; los movimientos están en Contabilidad (`/core/ledger`) | La matriz da a `lodging`/`transport` solo escritura sobre `ledger`. |
| 5 | `audit/me` para todos | Funciona; pero `client` no escribe auditoría | La matriz da a `client` sin acceso a `audit_log`. |
| 6 | Selector geográfico del prototipo con condados de EE. UU. | País → división → ciudad (con sugerencias) → zona | Se simplificó; la captura manual sigue disponible sin conexión. |
| 7 | "Cifrado KMS" en SNS | Topics sin cifrado KMS | Un topic cifrado con la clave administrada por AWS impide que CloudWatch publique alarmas; se puede cifrar con una CMK propia después. |
| 8 | TLS 1.2 mínimo | Declarado en CloudFront; AWS solo lo aplica con dominio propio + certificado | Limitación de CloudFront con el certificado por defecto. |
| 9 | 66 pruebas E2E adaptadas del prototipo | 149 pruebas de backend + 8 de frontend + 2 specs Playwright nuevos | El prototipo (`app.js` ~1.700 líneas) se reemplazó por clases asíncronas; sus pruebas dependían de funciones globales y `localStorage`. |

## 4. Limitaciones conocidas
- `GET /core/profiles` usa `Scan` sobre `users` (máx. 500 filas): suficiente para el alcance, no para miles de perfiles (añadir un índice de directorio).
- Las notificaciones son de **mejor esfuerzo** y dependen de confirmar el correo en SNS; el correo SNS es texto plano y puede caer en spam (SES queda como mejora).
- El correo de Cognito por defecto tiene un límite diario bajo; para producción real conviene SES.
- Las tasas de cambio vienen de un servicio público gratuito sin garantía; son informativas.
- El rol `infra` de GitHub tiene permisos amplios acotados al prefijo `er-` (se mitiga con entorno protegido).
- Cifrado de documentos: la clave KMS cifra con `Encrypt/Decrypt` directo (límite 4 KB, suficiente para tipo y número).

## 5. Trazabilidad (requisito → implementación → prueba)

| Requisito del caso / PDF | Implementación | Prueba |
|---|---|---|
| Lambda valida y verifica disponibilidad | `client/services/bookings.py` + `shared/waitlist.py:event_reserve_op` | `test_last_seat_race_only_one_wins`, `test_capacity_exceeded_409_and_waitlist_202` |
| DynamoDB con índices por actividad y fecha | `events`: `category-date`, `company-date`, `status-date`; `bookings`: `event`, `customer`, `company`, `ticket` | `test_catalog_search_filters_and_order`, `test_terraform_uses_the_backend_sources_of_truth` |
| SNS a cliente y administradores con detalle y confirmación | `shared/notifications.py`, filtro `recipient_id`, copia `ADMIN` | `test_booking_flow_totals_ledger_notifications`, `test_register_client_and_company_assigns_group_and_subscription` |
| Frontend estático en S3 + CloudFront | módulos `s3_frontend`, `cloudfront` (OAC, CSP, HSTS) | 🟡 `test_security_baselines` |
| CI/CD con pruebas antes del despliegue | `validate.yml` reutilizado por los tres `deploy-*` | 🟡 lectura de workflows |
| Frontend y backend automatizados | `deploy-backend` (alias `live` + humo), `deploy-frontend` (SSM → `config.js`) | `scripts/*` probados; 🟡 workflows |
| Notificaciones de errores | topic de alertas, alarmas, `scripts/notify_failure.sh` | 🟡 |
| IaC con pipeline | `infrastructure/`, `bootstrap/`, `deploy-infra` | `tofu fmt`, verificador estático |
| Concurrencia y escalabilidad | escrituras condicionales + transacciones, on-demand | `test_last_seat_race_only_one_wins`, `test_idempotency_same_key_same_booking` |
| Bonus: lista de espera | `WaitlistService` | `test_cancel_releases_reverses_and_promotes_in_order_skipping_misfits`, `test_waitlist_misfit_keeps_its_place` |
| Bonus: monitoreo CloudWatch | módulo `cloudwatch` (alarmas, anomalía, panel, EMF) | 🟡 `test_fleet_updates_and_logs_are_pure_json` (formato) |
| Modalidades y descuentos con tope 100 % | `shared/pricing.py` | `test_pricing.py` |
| Códigos exactos (mayúsculas/símbolos) | `promo_codes` PK `event_id`+`code` | `test_promo_codes_rules`, `test_promo_validation_free_and_exact` |
| Vinculaciones (misma ciudad y zona, única, decide el destinatario, definitiva) | `shared/links.py` | `test_link_flow_rules`, `test_provider_search_same_city_and_zone_only` |
| Solicitudes: techo(participantes/capacidad), asientos, reverso | `shared/service_requests.py`, `client/services/packages.py` | `test_transport_vehicle_count_is_ceiling`, `test_accept_creates_income_expense_and_client_charge_with_frozen_rate` |
| Moneda original + tasa congelada; sin tasa → equivalencia nula | `shared/fx.py`, `shared/accounting.py` | `test_ledger_without_fx_is_not_equivalent`, `test_missing_fx_blocks_cross_currency_package` |
| CSV con BOM y saltos reales | `AccountingService.export_csv` | `test_ledger_manual_summary_and_csv` |
| Privacidad: perfil público y documento cifrado | `users_util.public_profile`, `DocumentVault` | `test_public_profiles_hide_sensitive_data_and_filter`, `test_private_document_is_encrypted_and_only_owner_reads` |
| Autorización por rol y propiedad en cada ruta | `shared/deps.py`, comprobaciones en servicios | `test_every_route_is_protected_with_correct_status` (>60 rutas), `test_cross_company_resources_are_forbidden` |
| Permisos mínimos por Lambda | `permissions.json` → IAM y `DynamoRepository` | 27 `test_denied_tables_raise` + `test_read_only_and_write_only_modes` |
| Modo local no arranca en AWS | `shared/auth.assert_safe_mode` | `test_local_auth_refuses_to_start_inside_aws`, `test_header_based_auth_is_ignored_outside_local_mode` |
| Errores 500 sin detalles + `request_id` | `shared/app_factory.py` | `test_internal_errors_hide_details_and_have_request_id` |
| Cliente con 7 secciones; módulos por rol | `client/module.js`, `main.js` | integración: `deepEqual` de la navegación |
| Escape de HTML, token en `sessionStorage`, sin `alert()` | `shared/dom.js`, `AuthService`, `Toast` | unitarias + `npm run check` |
