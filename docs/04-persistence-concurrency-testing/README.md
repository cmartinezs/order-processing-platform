# 04. Persistencia, concurrencia y pruebas (10 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Utilizaría Spring Data JPA y PostgreSQL para persistir agregados y controlar transacciones locales, complementados con SQL explícito para las operaciones que requieren garantías de concurrencia. Cada contexto mantiene sus datos bajo su propia autoridad. La coordinación distribuida sigue el modelo Saga, Outbox e Inbox de la [actividad 3](../03-distributed-consistency/README.md).

El modelo de ejecución inicial será Spring MVC con Java 21 y virtual threads, sujeto a pruebas comparativas. La capacidad de procesamiento estará limitada por los recursos reales: conexiones PostgreSQL, CPU, cuotas del proveedor y backlog, no por el número de threads disponibles.

La estrategia de pruebas combina JUnit 5, Mockito, Testcontainers, pruebas de contratos y escenarios de fallos distribuidos. Los ejemplos son diseños de pruebas a implementar; no constituyen resultados de una suite ejecutada.

## Índice

1. [Spring Data JPA y PostgreSQL](01-jpa-postgresql.md)
2. [Manejo de transacciones y consistencia de datos](02-transactions-consistency.md)
3. [Configuración de HikariCP y administración de conexiones](03-hikaricp-connections.md)
4. [Uso de Virtual Threads, CompletableFuture, @Async o WebFlux](04-concurrency-model.md)
5. [Manejo de backpressure](05-backpressure.md)
6. [Pruebas unitarias con JUnit 5 y Mockito](06-unit-testing.md)
7. [Pruebas de integración con Testcontainers sobre PostgreSQL](07-integration-testing.md)
8. [Contract testing entre microservicios](08-contract-testing.md)
9. [Escenarios críticos de prueba](09-critical-test-scenarios.md)

## Supuestos y criterios de implementación

- Spring Boot 3.4+ en una línea 3.x soportada y compatible con JUnit 5 y las integraciones seleccionadas; fijaría las versiones mediante BOM y pruebas de compatibilidad antes del build.
- PostgreSQL administrado en Cloud SQL regional. Una instancia física compartida inicialmente, con bases lógicas, roles y migraciones separados por contexto.
- No se dispone de métricas reales de carga. Pools, límites, deadlines y umbrales son hipótesis iniciales, no capacidades certificadas.
- Los ejemplos SQL y Java son fragmentos ilustrativos de la implementación propuesta, salvo que se indique explícitamente otra cosa.

La clave física de `orders` se establece como `id`. La columna `order_id` de tablas dependientes referencia `orders(id)`; esta convención aclara la diferencia de nomenclatura del ejemplo de historial de la actividad 3 y el de idempotencia de la actividad 2. El identificador de integración sigue siendo `orderId`.

## Estrategia de persistencia y ejecución

### Modelo y concurrencia

```mermaid
erDiagram
    ORDERS ||--|{ ORDER_ITEMS : contains
    ORDERS ||--|| ORDER_SAGAS : coordinates
    ORDER_SAGAS ||--o{ SAGA_STEPS : tracks
    ORDERS ||--|{ ORDER_STATUS_HISTORY : records
    ORDERS ||--o{ IDEMPOTENCY_RECORDS : protects
    ORDERS {
        uuid id PK
        uuid customer_id
        string client_order_reference
        string status
        bigint amount_minor
        string currency
        bigint version
    }
    ORDER_ITEMS {
        uuid order_id FK
        string sku
        bigint quantity
        bigint unit_price_minor
    }
    ORDER_SAGAS {
        uuid saga_id PK
        uuid order_id FK
        string expected_operation_id
        timestamp deadline_at
        bigint version
    }
```

Cada contexto controla sus agregados y migraciones Flyway. Spring Data JPA cubre la persistencia habitual; SQL explícito protege reclamaciones concurrentes, idempotencia y movimientos de inventario. Se utilizan transacciones locales cortas con `READ COMMITTED`, control optimista para agregados y bloqueos o actualizaciones condicionales para invariantes críticas. No se mantienen locks SQL durante llamadas remotas.

| Alternativa | Uso propuesto |
| --- | --- |
| Virtual Threads | Spring MVC y operaciones bloqueantes JPA/HTTP con límites explícitos |
| CompletableFuture | Composición de tareas independientes con ejecutores controlados |
| `@Async` | Trabajo local no crítico o disparo de trabajo durable; no sustituye Pub/Sub/Outbox |
| WebFlux | Cargas realmente no bloqueantes con una cadena de dependencias compatible; no envolver JPA bloqueante sin aislamiento |

### Capacidad y backpressure

Ejemplo de presupuesto inicial de 300 conexiones utilizables (hipotético):

| Despliegue | Instancias máximas | Pool | Conexiones |
| --- | ---: | ---: | ---: |
| Order API | 8 | 8 | 64 |
| Order Worker | 4 | 6 | 24 |
| Inventory Worker | 5 | 8 | 40 |
| Payment Worker | 4 | 6 | 24 |
| Notification Worker | 3 | 4 | 12 |
| Aplicaciones | | | 164 |
| Mantenimiento y migraciones | | | 16 |
| Margen para picos y revisiones | | | 120 |
| Total | | | 300 |

Se deben contabilizar nuevas unidades de despliegue y revisiones coexistentes; el margen no garantiza dos despliegues completos simultáneos. HikariCP limita conexiones, no duración de consultas. La capacidad real depende de CPU, locks, latencia SQL y cuotas externas.

```mermaid
flowchart LR
    C[Cliente] --> A[Admisión Order API]
    A --> D[(Orders DB + Outbox)]
    D --> P[Publicador con lotes limitados]
    P --> B[Pub/Sub]
    B --> W[Worker push con concurrencia limitada]
    W --> I[(Inbox + intención durable)]
    I --> E[Ejecutor limitado]
    E --> X[Proveedor externo]
    M[Monitoreo de capacidad] -.-> A
    M -.-> W
    M -.-> E
```

### Estrategia de pruebas

```mermaid
flowchart BT
    U[Unitarias: JUnit 5 y Mockito] --> I[Integración: Testcontainers PostgreSQL]
    I --> C[Contratos: OpenAPI, AsyncAPI y Spring Cloud Contract]
    C --> E[E2E: flujos completos y compensaciones]
    F[Carga, seguridad e inyección de fallos] -.-> I
    F -.-> E
```

| Escenario crítico | Evidencia esperada |
| --- | --- |
| Fallo antes del commit de orden y Outbox | No queda una orden parcialmente aceptada |
| Caída tras publicar y antes de marcar Outbox | Reentrega sin duplicar efectos |
| Dos solicitudes concurrentes con la misma clave | Una sola orden durable |
| Reservas concurrentes sobre stock limitado | Stock nunca negativo ni reserva duplicada |
| Timeout posterior a cobro efectivo | Reconciliación sin segundo cobro |
| Pago rechazado después de reservar | Liberación confirmada antes de cancelar |
| Cambio incompatible de contrato | Pipeline bloquea el cambio |

El [catálogo de pruebas](09-critical-test-scenarios.md) desarrolla 17 escenarios con criterios de aceptación. Las pruebas sobre PostgreSQL real verifican restricciones, locks y semántica transaccional que una base en memoria podría no reproducir. Estos son diseños de pruebas, no resultados ejecutados.
