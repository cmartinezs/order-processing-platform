# Order Processing Platform

Propuesta técnica para la modernización progresiva de una plataforma de procesamiento de órdenes.

**Java 21 · Spring Boot · PostgreSQL · Google Cloud Platform**

## Resumen ejecutivo

La arquitectura propuesta separa las responsabilidades de órdenes, inventario, pagos y notificaciones. El procesamiento comercial se coordina mediante una Saga persistente y comunicación asíncrona con Pub/Sub. La API confirma la aceptación durable de la orden sin esperar el pago ni la reserva; el cliente consulta su evolución. La consistencia se protege mediante transacciones locales, Transactional Outbox, Transactional Inbox e idempotencia de negocio. El resultado de un pago incierto se reconcilia antes de generar otro efecto financiero.

La solución parte de Cloud Run y Cloud SQL, con identidades administradas, acceso de mínimo privilegio y observabilidad distribuida. Propongo una extracción progresiva desde el monolito mediante Strangler Fig, manteniendo un único propietario de escritura por contexto durante la transición.

## Arquitectura general

```mermaid
flowchart TB
    C[Cliente] -->|HTTPS / OAuth2| LB[Application Load Balancer]
    LB --> A[Order API]
    A --> ODB[(Orders DB)]
    W[Order Worker: Saga y Outbox] --> ODB
    W -->|Comandos y eventos| B[Cloud Pub/Sub]
    B -->|Resultados| W
    B --> I[Inventory Service]
    I --> IDB[(Inventory DB)]
    I --> B
    B --> P[Payment Service]
    P --> PDB[(Payments DB)]
    P --> B
    P -->|Cobro y consulta idempotente| X[Proveedor de pagos]
    B --> N[Notification Service]
    N --> NDB[(Notifications DB)]
```

Order API y Order Worker son unidades de despliegue de un mismo bounded context. Las bases representan propiedad lógica exclusiva; inicialmente pueden coexistir en una instancia regional Cloud SQL. Los workers se mantienen privados. El [C4 completo](docs/01-architecture/07-c4-diagram.md) incluye los límites y dependencias de infraestructura.

## Flujo comercial

```mermaid
flowchart LR
    A[PENDING_INVENTORY] -->|Reserva confirmada| B[PENDING_PAYMENT]
    B -->|Pago confirmado| C[PENDING_STOCK_COMMIT]
    C -->|Stock comprometido| D[CONFIRMED]
    B -->|Resultado incierto| U[PAYMENT_UNKNOWN]
    U -->|Reconciliación exitosa| C
    B -->|Rechazo definitivo| E[COMPENSATING]
    E -->|Compensaciones confirmadas| F[CANCELLED]
```

Vista simplificada del camino principal y dos alternativas. La [máquina de estados completa](docs/03-distributed-consistency/08-order-states-traceability.md) contempla rechazo de inventario, resultados tardíos y revisión manual. Una orden confirmada requiere evidencia de pago exitoso y compromiso definitivo de stock. La notificación no condiciona esa confirmación.

## Decisiones principales

| Situación | Decisión propuesta |
| --- | --- |
| Orden persistida sin evento | Outbox en la misma transacción; publicación recuperable con leases. |
| Entregas repetidas y reservas duplicadas | Inbox transaccional, identificadores comerciales únicos y restricciones PostgreSQL. |
| Proveedor de pagos intermitente | Intención durable, clave idempotente, polling y reconciliación; no asumir que un timeout equivale a rechazo. |
| Fallos en cascada | Desacoplamiento asíncrono, Circuit Breaker, timeouts, Bulkhead y reintentos acotados. |
| Diagnóstico difícil | Logs estructurados, trazas distribuidas, métricas e historial de transiciones. |
| Claves JSON persistentes | Identidad de runtime mediante ADC y federación de identidades para CI/CD; Secret Manager para secretos propios. |

## Supuestos y alcance

- El negocio admite aceptación asíncrona (`202 Accepted`) y consistencia eventual.
- El proveedor permite operaciones idempotentes y consultas de estado; si no las permite, las operaciones inciertas requieren revisión antes de reintentar.
- No se almacenan datos de tarjeta; se utiliza una referencia segura a un medio de pago. Los precios se determinan mediante información comercial autorizada.
- La capacidad, los límites de conexiones y los SLO iniciales requieren mediciones con carga real. La arquitectura no presupone tráfico, presupuesto ni requisitos regulatorios que no se hayan especificado.
- La entrega es una propuesta de arquitectura e implementación. Los fragmentos Java, SQL y configuración son ilustrativos; no se afirma que exista un sistema desplegado ni que se hayan ejecutado pruebas de integración o carga.

## Actividades

Cada actividad contiene un resumen técnico, diagramas y un índice de respuestas independientes.

| Actividad | Criterios | Puntos de la rúbrica |
| --- | ---: | ---: |
| [01. Diseño de arquitectura y definición de servicios](docs/01-architecture/README.md) | 7 | 12 |
| [02. Diseño de APIs y procesamiento de órdenes](docs/02-api-design/README.md) | 7 | 10 |
| [03. Consistencia distribuida, eventos y resiliencia](docs/03-distributed-consistency/README.md) | 9 | 15 |
| [04. Persistencia, concurrencia y pruebas](docs/04-persistence-concurrency-testing/README.md) | 9 | 10 |
| [05. Seguridad, despliegue y observabilidad en GCP](docs/05-security-deployment-observability/README.md) | 10 | 8 |
| [06. Decisiones arquitectónicas y gestión de producción](docs/06-architecture-decisions-operations/README.md) | 5 | 5 |
| **Total** | **47** | **60** |

Los puntos indican la ponderación del enunciado, no una calificación obtenida.

## Artefactos técnicos

| Artefacto | Descripción |
| --- | --- |
| [OpenAPI 3.1](contracts/openapi/order-api-v1.yaml) | Contrato REST de creación, consulta y errores. |
| [AsyncAPI 3.0](contracts/asyncapi/order-processing-v1.yaml) | Contratos de comandos y eventos de integración. |
| [ADRs](docs/06-architecture-decisions-operations/02-architecture-decision-records.md) | Alternativas, decisiones y consecuencias. |
| [Escenarios críticos de prueba](docs/04-persistence-concurrency-testing/09-critical-test-scenarios.md) | Criterios verificables de integridad, resiliencia y seguridad. |
| [SLO](docs/05-security-deployment-observability/10-slos.md) | Objetivos iniciales, indicadores y alertas. |
| [Gestión de incidentes](docs/06-architecture-decisions-operations/04-incident-management.md) | Diagnóstico, contención, recuperación y reconciliación. |
