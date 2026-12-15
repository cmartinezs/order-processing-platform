# 5.9. Logging estructurado, métricas, trazas y alertas

[Volver a la actividad](README.md)

La observabilidad debe permitir responder qué orden falló, en qué etapa, qué dependencia originó el problema y si es seguro reintentar. Correlacionaría los datos técnicos con el historial durable de la Saga, sin utilizar los logs como fuente de verdad de negocio.

## Logs estructurados

Emitiría JSON a stdout/stderr desde Spring Boot y Logback. Cloud Run recoge los logs en Cloud Logging. Configuraría MDC y un encoder estructurado para incluir servicio, revisión, ambiente, identificadores y motivo del resultado.

```json
{
  "severity": "WARN",
  "message": "Payment outcome unknown; reconciliation scheduled",
  "service": "payment-worker",
  "environment": "production",
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "eventId": "ef61c18a-bf58-486b-9301-45f35dc6b7ef",
  "correlationId": "0195b5e0-0001-7000-8000-000000000001",
  "reasonCode": "PROVIDER_TIMEOUT",
  "logging.googleapis.com/trace": "projects/example-project/traces/4bf92f3577b34da6a3ce929d0e0e4736"
}
```

No registraría credenciales, tokens, datos personales innecesarios ni payloads de pago. Los registros de transiciones de estado permanecen en la base de datos. Retención y acceso a logs dependerán de requisitos regulatorios y operación.

## Métricas

Usaría Spring Boot Actuator, Micrometer y OpenTelemetry. Exportaría métricas y trazas a los backends GCP mediante OTLP y un collector autorizado (configuración explícita, por ejemplo collector sidecar por servicio); logs JSON permanecerán en stdout. Evitaría instrumentación duplicada entre agente, SDK y librerías. El collector requiere permisos de escritura apropiados, como `roles/monitoring.metricWriter` y `roles/cloudtrace.agent`, según exportador; limitaría acceso y no expondría su endpoint públicamente.

| Área | Indicadores |
| --- | --- |
| API | tasa de solicitudes, errores 5xx, rechazos, histogramas p50/p95/p99 |
| Pub/Sub | mensajes pendientes, edad del mensaje no confirmado más antiguo, redeliveries, mensajes en DLQ |
| Outbox | pendientes, edad del más antiguo, fallos de publicación, leases vencidos |
| Saga | duración de procesamiento, estados pendientes por antigüedad, compensaciones y revisión manual |
| Pagos | latencia y errores del proveedor, incertidumbre, reconciliación y circuit breaker |
| PostgreSQL / HikariCP | conexiones, espera del pool, timeouts, locks, CPU y latencia SQL |
| Cloud Run | instancias, concurrencia, memoria, CPU, tiempos de arranque |

Los IDs de orden, cliente o evento no serán etiquetas de métricas, porque producirían cardinalidad excesiva; permanecerán en logs y trazas.

## Trazas distribuidas

Propagaría contexto W3C Trace Context desde HTTP hacia los atributos de mensajes Pub/Sub y almacenaría el contexto en Outbox cuando corresponda. Los consumidores extraerán contexto y crearán spans de procesamiento; para trabajo diferido o redelivery se usarán span links cuando sea más representativo que mantener una única traza abierta. `correlationId` permite unir operaciones de negocio incluso si se muestrean trazas o existe una nueva traza durante reconciliación.

```mermaid
flowchart LR
    A[HTTP POST] --> B[Transacción Order + Outbox]
    B --> C[Publicación Pub/Sub]
    C --> D[Inventory Consumer]
    D --> E[Payment Worker]
    E --> F[Proveedor externo]
    F --> G[Compromiso inventario]
    G --> H[Order Confirmed]
    A -.-> O[Cloud Trace / Logging]
    D -.-> O
    E -.-> O
    G -.-> O
```

## Alertas y diagnóstico

| Señal inicial (a calibrar) | Acción operacional |
| --- | --- |
| Burn rate elevado de SLO | Avisar guardia, identificar revisión y dependencia |
| Outbox pendiente más antiguo > 60 s durante 5 min | Revisar publicador, leases, IAM y broker |
| DLQ con mensajes nuevos | Inspeccionar causa, clasificar, remediar antes de replay |
| Pago desconocido > 10 min | Reconciliar; nunca ordenar nuevo cobro sin evidencia |
| Espera Hikari sostenida o conexiones > 80% del presupuesto | Revisar locks, consultas y admisión; no escalar sin control |
| Saga en compensación > 5 min | Revisar acciones pendientes y consistencia financiera |

El dashboard combinará señales de los cuatro contextos. Cada alerta tendrá propietario, severidad, enlace al runbook y condiciones de recuperación. Evitaría alertar por cada excepción transitoria aislada; priorizaría impacto sostenido y riesgo comercial.

Ejemplo de consulta en Logs Explorer:

```text
resource.type="cloud_run_revision"
jsonPayload.orderId="0195b5e0-0001-7000-8000-000000000001"
```

Luego contrastaría el historial de la orden, Outbox, Inbox y estado de pago conforme a [3.8](../03-distributed-consistency/08-order-states-traceability.md). El acceso operacional será de lectura por defecto; el replay y las compensaciones requieren permisos y auditoría independientes.

Referencias: [Cloud Run logging](https://docs.cloud.google.com/run/docs/logging), [instrumentación GCP](https://docs.cloud.google.com/stackdriver/docs/instrumentation/choose-approach), [OpenTelemetry](https://opentelemetry.io/docs/).
