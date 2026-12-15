# 2.6. Estrategia de idempotencia para evitar órdenes duplicadas ante reintentos del cliente

[Volver a la actividad](README.md)

Un cliente puede perder la respuesta de una solicitud POST aunque la transacción se haya confirmado. Si el servidor crea una orden nueva en cada reintento, se producen duplicidades comerciales. No resolvería este problema con una comprobación previa en memoria ni con una consulta `exists` seguida de un INSERT: dos instancias concurrentes podrían superar esa validación.

## Contrato de idempotencia

El cliente enviará `Idempotency-Key`, un identificador opaco de 16 a 128 caracteres, generado una vez por intento lógico y reutilizado ante errores de transporte. La clave se aísla por cliente autenticado y operación lógica (`CREATE_ORDER`), no por instancia del servicio.

Adicionalmente, `clientOrderReference` identifica la operación comercial y permanece estable incluso si expira el registro de idempotencia o el cliente migra de versión de API.

| Situación | Resultado |
| --- | --- |
| Clave nueva, referencia comercial nueva | Crear una orden y devolver 202. |
| Misma clave, misma solicitud semántica y versión HTTP | Reproducir el 202 original, cuerpo y Location. |
| Misma clave, distinta solicitud semántica | 409 `IDEMPOTENCY_CONFLICT`. |
| Clave diferente, referencia comercial existente | 409 `ORDER_REFERENCE_CONFLICT`; no crear otra orden. |
| Resultado de commit desconocido para el cliente | Reintentar con la misma clave. |

La clave no sustituye autorización: se exige un token válido y permisos en cada solicitud, incluidos los reintentos.

## Persistencia

```sql
CREATE TABLE idempotency_records (
    customer_id UUID NOT NULL,
    operation VARCHAR(40) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    request_hash BYTEA NOT NULL,
    hash_version SMALLINT NOT NULL,
    api_version VARCHAR(12) NOT NULL,
    order_id UUID,
    response_status INTEGER,
    response_body JSONB,
    response_location TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (customer_id, operation, idempotency_key),
    FOREIGN KEY (order_id) REFERENCES orders(id)
);

ALTER TABLE orders
    ADD CONSTRAINT uq_orders_customer_reference
    UNIQUE (customer_id, client_order_reference);
```

El fingerprint se calcula sobre un comando normalizado: referencia comercial, SKU ordenados de manera determinista, cantidades, moneda y referencia de pago. Se rechazan SKU repetidos para evitar interpretaciones ambiguas. No se incluye el token de autenticación, ni valores volátiles del catálogo, ni fechas generadas por el servidor. Usaría HMAC-SHA-256 con clave protegida y versión de material criptográfico (incluyendo el algoritmo) para evitar persistir datos sensibles del request y permitir rotación durante la retención. `hash_version` identifica esa versión; ante un replay se recalcula el fingerprint con la clave original. Véase [rotación y permisos](../05-security-deployment-observability/04-secret-manager.md). El material de verificación anterior debe conservarse mientras existan registros que lo utilicen.

## Algoritmo transaccional

Con PostgreSQL y aislamiento `READ COMMITTED`, primero reclamaría la clave mediante una inserción con conflicto controlado:

```sql
INSERT INTO idempotency_records (
    customer_id, operation, idempotency_key,
    request_hash, hash_version, api_version, expires_at
) VALUES (
    :customerId, 'CREATE_ORDER', :key,
    :hash, :hashVersion, 'v1', now() + interval '7 days'
)
ON CONFLICT (customer_id, operation, idempotency_key)
DO NOTHING;
```

Si la inserción afecta cero filas, otra transacción ya reclamó la clave. En una sentencia posterior de la misma transacción se consulta el registro confirmado y se compara el fingerprint. PostgreSQL puede esperar a que finalice la transacción competidora; el tiempo de espera se limita para no agotar conexiones.

Si se reclama la clave, se crea la orden utilizando datos comerciales locales vigentes, se guarda la referencia única y se registran `OrderCreated` y `ReserveInventory` en Outbox. Finalmente se actualiza el registro de idempotencia con la respuesta. Todo ocurre en la misma transacción y datasource.

```java
// Pseudocódigo del caso de uso ejecutado por el decorador transaccional.
OrderAcceptance execute(CreateOrderCommand command) {
    var scope = command.idempotencyScope();
    var claim = idempotency.tryClaim(scope, command.fingerprint());
    if (!claim.acquired()) {
        var existing = idempotency.find(scope).orElseThrow();
        existing.assertSameRequest(command);
        return existing.acceptanceFor(command.apiVersion());
    }

    var order = Order.create(command, prices.authoritativeLocalSnapshot());
    orders.save(order); // Restricción única de referencia comercial
    outbox.append(IntegrationMessage.orderCreated(order));
    outbox.append(IntegrationMessage.reserveInventory(order));
    var result = OrderAcceptance.from(order);
    idempotency.complete(scope, result);
    return result;
}
```

La transacción se ejecuta mediante el decorador de la [arquitectura hexagonal](../01-architecture/03-hexagonal-architecture.md). La respuesta HTTP se construye después del commit. Una violación de la restricción comercial debe causar rollback y mapearse a 409 fuera de la transacción; no se captura para continuar usando una transacción PostgreSQL abortada. Si el lock excede el presupuesto de tiempo se responde 503 y el cliente conserva la misma clave. No se hacen llamadas de red a Pub/Sub ni a proveedores dentro de la transacción.

```mermaid
sequenceDiagram
    participant A as Solicitud A
    participant B as Solicitud B
    participant D as PostgreSQL
    A->>D: INSERT clave K
    B->>D: INSERT clave K (espera)
    A->>D: Orden + Outbox + respuesta
    A->>D: COMMIT
    D-->>A: Commit confirmado
    D-->>B: Conflicto, cero filas
    B->>D: SELECT registro confirmado
    D-->>B: Misma respuesta y orderId
```

Si A falla antes del commit, la transacción se revierte y B puede reclamar la clave y ejecutar la operación. No queda una clave incompleta visible ni una orden sin Outbox.

## Retención y evolución

Propongo siete días iniciales de retención para respuestas aceptadas, alineados posteriormente con la ventana de reintentos acordada. El job de limpieza elimina registros expirados en lotes; una carrera excepcional con limpieza que impida leer el registro reclamado se trata como error transitorio y se reintenta, no como autorización para crear otra orden. La restricción comercial permanece durante todo el período en que una referencia pueda reutilizarse; si se archivan órdenes, se conserva un registro de unicidad durante el horizonte contractual.

Durante una migración de API, el scope de idempotencia sigue siendo el mismo. Para versiones semánticamente equivalentes se comparte la normalización y se puede proyectar la respuesta original al nuevo contrato a partir de un snapshot estable; si no es posible hacerlo inequívocamente, se devuelve 409 y se indica consultar la orden existente. Nunca se ejecuta nuevamente la creación por un cambio de versión.

Esta estrategia evita órdenes duplicadas por reintentos, pero no sustituye la idempotencia de consumidores ni de operaciones de pago. Esas garantías se desarrollan en la actividad de consistencia distribuida.

## Referencias

- [PostgreSQL — INSERT y ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html).
- [PostgreSQL — Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html).
