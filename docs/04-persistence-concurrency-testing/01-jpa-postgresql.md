# 4.1. Spring Data JPA y PostgreSQL

[Volver a la actividad](README.md)

## Propiedad y modelo de datos

Implementaría el adaptador de persistencia con Spring Data JPA para el ciclo de vida de agregados y consultas habituales. Para operaciones atómicas de reclamación, bloqueo y procesamiento por lotes utilizaría SQL nativo mediante JdbcTemplate o repositorios especializados. No intentaría resolver todos los problemas de concurrencia únicamente mediante el ORM.

| Base lógica | Tablas de negocio | Tablas de soporte |
| --- | --- | --- |
| Orders | orders, order_items, order_sagas, saga_steps, order_status_history | idempotency_records, inbox_events, outbox_events |
| Inventory | inventory_stock, inventory_reservations, reservation_lines, inventory_movements (restitución excepcional) | inbox_events, outbox_events |
| Payments | payments, payment_operations | inbox_events, outbox_events (webhook_receipts solo si se habilita el adaptador opcional) |
| Notifications | notifications, delivery_attempts | inbox_events, outbox_events cuando se emitan resultados |

Order API y Order Worker comparten la base Orders porque son dos unidades de despliegue del mismo bounded context. No compartiría entidades JPA, tablas ni repositorios entre contextos distintos. Los identificadores externos se conservan como referencias, sin claves foráneas entre bases.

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

Outbox e Inbox conservan identidades de integración y no requieren una relación FK a todos los tipos de agregado. El esquema definitivo debe mantener las restricciones descritas en [idempotencia REST](../02-api-design/06-request-idempotency.md) e [idempotencia de consumidores](../03-distributed-consistency/03-consumer-idempotency.md).

## Mapeo del agregado

Ejemplo parcial del adaptador, separado del dominio:

```java
@Entity
@Table(name = "orders", uniqueConstraints = @UniqueConstraint(
    name = "uq_orders_customer_reference",
    columnNames = {"customer_id", "client_order_reference"}))
class OrderEntity {
    @Id
    private UUID id;

    @Column(name = "customer_id", nullable = false)
    private UUID customerId;

    @Column(name = "client_order_reference", nullable = false)
    private String clientOrderReference;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private OrderStatus status;

    @Version
    private Long version;

    // Snapshot de importe, moneda, líneas y metadatos omitido.
}

interface OrderJpaRepository extends JpaRepository<OrderEntity, UUID> {
    Optional<OrderEntity> findByIdAndCustomerId(UUID id, UUID customerId);
}
```

El mapper debe preservar la versión de la entidad administrada; no reconstruiría una entidad con versión nula en cada actualización. Para modificaciones de órdenes existentes cargaría el registro y aplicaría el cambio del dominio sobre esa entidad. Para las transiciones de Saga utilizaría un bloqueo explícito de la orden, además del control optimista para detectar escrituras no coordinadas. La versión ORM no se confundirá con la versión de esquema de un evento.

Usaría UUID para identidades, `TIMESTAMPTZ` e `Instant` para fechas, y montos en unidades menores (`BIGINT`, con aritmética exacta y validación de límites), tal como se definió en la API. Persistiría el snapshot comercial para que los cambios de precios no modifiquen órdenes aceptadas.

## Migraciones, consultas y operación

- Flyway por contexto; `ddl-auto: validate` en producción, nunca `update` como mecanismo de migración.
- `spring.jpa.open-in-view: false`; obtener y mapear datos dentro del caso de uso.
- Índices para `customer_id, client_order_reference`, búsquedas por propietario y fecha, deadlines de Saga y operaciones pendientes. Evaluar `EXPLAIN (ANALYZE, BUFFERS)` sobre datos representativos.
- Consultas paginadas y proyecciones DTO; evitar N+1 mediante fetch plan explícito. No cargar relaciones completas para consultas de estado.
- Retención y archivo de Outbox, Inbox e historial con políticas compatibles con la ventana de replay y unicidad de negocio.
- Backups, PITR y pruebas de restauración. Si la instancia compartida genera contención, separar físicamente los contextos con mayor carga.

Si JPA y JDBC participan en la misma operación, deben usar el mismo DataSource y gestor de transacciones local. Las actualizaciones SQL sobre registros también administrados por JPA requieren sincronización (`flush` y recarga/clear según corresponda) para evitar estados obsoletos. Prefiero un único mecanismo de escritura por agregado dentro de cada caso de uso.
