# Guion de presentación (≈ 12 minutos)

1. **El problema (1 min).** Prototipo con todo en `localStorage` y un backend en memoria: no hay persistencia, identidad ni concurrencia reales.
2. **La solución (2 min).** Mostrar `docs/arquitectura.svg`. CloudFront → API Gateway (JWT de Cognito) → 5 Lambdas → DynamoDB; SNS para avisos; EventBridge para tasas; CloudWatch para observabilidad.
3. **Demo local (4 min)** — `python backend/local.py`:
   - Registrar empresa de eventos (código `123456`), crear un evento con capacidad 3.
   - Registrar cliente, cotizar *Pareja* (2 personas, 5 %), reservar y ver el tiquete `ER-XXXXXXXXXX`.
   - Segunda reserva de 2 personas → **lista de espera** (202). Cancelar la primera → se **promueve** la cola y aparece el **reverso** contable.
   - Como organizador: buscar asistente por «jose» (sin tildes), marcar asistencia; el cliente califica.
   - Hospedaje y transporte: vincular, **paquete integral**, aceptar → asientos con la **tasa congelada**.
4. **Decisiones técnicas (3 min).**
   - *Cupos sin sobre-reservas:* escritura condicional dentro de `TransactWriteItems` + idempotencia (`Idempotency-Key`). Mostrar la prueba de 6 hilos por el último cupo.
   - *Permisos mínimos verificables:* `permissions.json` genera IAM y también restringe el repositorio en las pruebas.
   - *Una sola fuente de verdad* para tablas: Terraform y backend leen el mismo JSON.
   - *Despliegue seguro:* alias `live` — la versión nueva se prueba antes de recibir tráfico; OIDC sin llaves.
5. **Calidad y honestidad (1,5 min).** 149 + 8 pruebas, 92 % de cobertura; qué **no** se pudo verificar aquí (`docs/CUMPLIMIENTO.md` §2).
6. **Cierre (0,5 min).** Siguientes pasos: primer `plan` real, SES, índice de directorio, dominio propio y WAF.

**Preguntas probables:** ¿Por qué 5 Lambdas? (aislamiento de permisos y despliegue). ¿Qué pasa si SNS falla? (no se revierte; métrica `NotificationFailures` + alarma). ¿Y si no hay tasa de cambio? (equivalencia nula, nunca se asume 1).
