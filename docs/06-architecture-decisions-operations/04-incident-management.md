# 6.4. Gestión de incidentes y diagnóstico en producción

[Volver a la actividad](README.md)

Adoptaría una operación basada en impacto al cliente, invariantes de negocio y SLO. Las alertas tendrán propietario y runbook. La prioridad durante un incidente será contener el impacto, preservar evidencia, restaurar capacidad segura y reconciliar operaciones pendientes.

## Clasificación inicial

| Severidad | Ejemplo | Respuesta propuesta |
| --- | --- | --- |
| SEV-1 | Cobros duplicados, stock negativo, indisponibilidad general o clave comprometida | Activación inmediata de guardia e incident commander; contener efectos comerciales |
| SEV-2 | Degradación significativa, backlog creciente o pagos pendientes por encima de umbral | Guardia y propietario del contexto; mitigación prioritaria |
| SEV-3 | Falla aislada recuperable, sin afectación relevante | Seguimiento por propietario y corrección planificada |

El incidente tendrá un responsable de coordinación, un líder técnico y un responsable de comunicación; en equipos pequeños una persona puede asumir varios roles. Las acciones de alto impacto, como reprocesamiento masivo, reembolsos o revocación de credenciales, exigirán autorización y registro.

## Procedimiento de respuesta

```mermaid
flowchart TD
    A[Alerta o reporte] --> B[Clasificar impacto y severidad]
    B --> C[Identificar servicio, revisión y dependencia]
    C --> D[Contener y preservar evidencia]
    D --> E[Mitigar o recuperar servicio]
    E --> F[Reconciliar órdenes, stock y pagos]
    F --> G{Invariantes y SLO recuperados}
    G -->|No| C
    G -->|Sí| H[Cierre y postmortem]
```

1. Confirmar alcance, momento de inicio, servicios afectados y releases recientes. Registrar el incidente con timestamps UTC.
2. Consultar dashboards de Cloud Monitoring, alertas, trazas y logs estructurados. Identificar dónde se origina el error, no solamente qué servicio lo observa.
3. Contener: aplicar límites de admisión, pausar nuevas operaciones de riesgo, abrir circuitos o revertir la revisión si corresponde.
4. Diagnosticar y remediar la dependencia concreta. Preservar estados durables, IDs y evidencia antes de ejecutar acciones correctivas.
5. Recuperar gradualmente y reconciliar órdenes no terminales, operaciones externas y backlog. Evitar producir una segunda tormenta de reintentos.
6. Cerrar solo cuando se confirme recuperación de SLO y se contabilicen todas las operaciones afectadas; si existen casos individuales pendientes, mantenerlos bajo seguimiento explícito y comunicar el riesgo residual.

## Runbook: orden pendiente o fallida

El operador parte con `orderId`, `correlationId` o una referencia comercial autorizada. En Logs Explorer:

```text
resource.type="cloud_run_revision"
jsonPayload.orderId="0195b5e0-0001-7000-8000-000000000001"
```

Correlacionaría los resultados con Cloud Trace mediante `traceId`. La investigación durable se realiza con acceso de lectura restringido al contexto correspondiente, utilizando vistas operacionales o consultas parametrizadas. La tabla `orders` utiliza `id` como clave física canónica según la actividad 4.

```sql
SELECT id, status, version
FROM orders
WHERE id = :order_id;

SELECT previous_status, new_status, reason_code, event_id, occurred_at
FROM order_status_history
WHERE order_id = :order_id
ORDER BY order_version;

SELECT event_id, event_type, status, attempts, next_attempt_at, lease_until
FROM outbox_events
WHERE aggregate_id = :order_id
ORDER BY created_at;
```

Los parámetros deben vincularse mediante el cliente SQL autorizado. Estos ejemplos son consultas de diagnóstico, no un acceso público a las bases. La aplicación no debe realizar joins entre contextos. Consultaría Inbox por el `eventId` esperado, y el contexto Payment por su operación comercial y referencia de proveedor.

| Evidencia | Diagnóstico y acción |
| --- | --- |
| Orden persistida, Outbox pendiente antiguo | Verificar worker, CPU, leases, permisos de publicación, cuotas y broker. Recuperar publicador sin generar nueva orden. |
| Outbox publicado, consumidor sin registro Inbox | Verificar suscripción, autenticación push, backlog y DLQ; comprobar destino y contrato antes de replay. |
| Inbox procesado, reserva repetida | Incidente de integridad: detener la operación afectada, verificar restricciones y reconciliar existencias. No borrar Inbox. |
| `PAYMENT_UNKNOWN` | Consultar referencia idempotente en proveedor, reconciliar mediante consulta; si se habilitan callbacks, verificar también sus evidencias. No generar otro cobro. |
| `PENDING_STOCK_COMMIT` | Verificar reserva y operación `commit`; no confirmar sin evidencia de compromiso. |
| `COMPENSATING` prolongado | Identificar acción pendiente y recuperar con la misma identidad. No marcar cancelada mientras exista efecto neto pendiente. |
| Latencia generalizada | Correlacionar espera de Hikari, locks, CPU, retries y proveedor; reducir admisión antes de aumentar instancias. |

## Reprocesamiento seguro

Aplicaría el procedimiento de [3.5](../03-distributed-consistency/05-dead-letter-reprocessing.md): conservar el identificador original, inspeccionar causa y corregirla, simular o probar en un ambiente aislado, autorizar replay dirigido y auditar resultado. Si se requiere una nueva operación comercial, se registra como un nuevo comando explícito, no como una modificación del evento original.

## Incidentes de seguridad

Ante sospecha de exposición de claves JSON: identificar cuentas y permisos afectados, preservar logs de auditoría, contener acceso, revocar o deshabilitar la clave conforme a la urgencia, validar identidades administradas y revisar operaciones no autorizadas. No esperar a que finalice un despliegue si existe evidencia de abuso activo; coordinar continuidad y seguridad según impacto. El procedimiento detallado se encuentra en [5.3](../05-security-deployment-observability/03-json-key-elimination.md).

## Postmortem y seguimiento

El postmortem será sin culpabilización, con cronología, impacto comercial, causa raíz y factores contribuyentes, detección, mitigación, recuperación, evidencias y acciones correctivas. Cada acción tendrá responsable, fecha objetivo y criterio de aceptación. Ejemplos: agregar una prueba de pago con respuesta perdida, limitar el pool o corregir un permiso IAM excesivo.

Mediría tiempo de detección, mitigación y recuperación, recurrencia, órdenes afectadas y consumo del error budget. Revisaría si las alertas detectaron el problema antes que los clientes y si el runbook permitió actuar sin producir efectos secundarios.
