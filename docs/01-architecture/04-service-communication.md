# 1.4. ¿Qué responsabilidades tendría cada servicio y cómo se comunicarían?

[Volver a la actividad](README.md)

El [diseño de servicios](01-service-decomposition.md) establece la propiedad de cada capacidad. En este apartado defino sus interacciones y contratos de comunicación.

## Comunicación síncrona y asíncrona

Usaría REST para operaciones que necesitan respuesta inmediata, como creación y consulta de órdenes, consultas autorizadas de disponibilidad y comunicación HTTP con el proveedor de pagos. La creación no esperará a que todos los servicios concluyan: confirmará la aceptación durable de la solicitud mediante HTTP `202 Accepted` y devolverá un identificador consultable.

Usaría Pub/Sub para el procesamiento de negocio. Order Service mantendrá una Saga orquestada persistente que emite comandos, recibe eventos de resultado y determina el siguiente paso. Esto evita una cadena síncrona entre órdenes, inventario, pagos y notificaciones.

| Productor | Destino lógico | Mensaje | Consumidor |
| --- | --- | --- | --- |
| Order | `inventory.commands.v1` | `ReserveInventory`, `CommitInventory`, `ReleaseInventory` | Inventory |
| Inventory | `inventory.events.v1` | `InventoryReserved`, `InventoryRejected`, `InventoryCommitted`, `InventoryCommitFailed`, `InventoryReleased` | Order |
| Order | `payments.commands.v1` | `ProcessPayment`, `RefundPayment` | Payment |
| Payment | `payments.events.v1` | `PaymentSucceeded`, `PaymentFailed`, `PaymentPending`, `PaymentRefunded` | Order |
| Order | `orders.events.v1` | `OrderCreated`, `OrderConfirmed`, `OrderCancelled` y cambios relevantes | Notification y otros interesados |

Los comandos tienen un destinatario de negocio; los eventos representan hechos y admiten múltiples suscripciones independientes. Cada consumidor tendrá sus propios permisos, políticas de reintento y dead-letter topic.

## Flujo normal

```mermaid
sequenceDiagram
    actor C as Cliente
    participant O as Order Service
    participant B as Pub/Sub
    participant I as Inventory Service
    participant P as Payment Service
    participant X as Proveedor de pagos
    participant N as Notification Service
    C->>O: POST /api/v1/orders
    Note over O: Orden + idempotencia + Outbox (TX local)
    O-->>C: 202 Accepted + orderId
    O->>B: ReserveInventory
    B->>I: Comando
    Note over I: Inbox + reserva + Outbox
    I->>B: InventoryReserved
    B->>O: InventoryReserved
    O->>B: ProcessPayment
    B->>P: Comando
    Note over P: Inbox + intención de pago durable
    P->>X: Cobro con clave idempotente
    X-->>P: Resultado confirmado
    P->>B: PaymentSucceeded
    B->>O: PaymentSucceeded
    O->>B: CommitInventory
    B->>I: Comando
    I->>B: InventoryCommitted
    B->>O: InventoryCommitted
    O->>B: OrderConfirmed
    B->>N: Evento de confirmación
    C->>O: GET /api/v1/orders/{id}
    O-->>C: CONFIRMED
```

Cada transición que modifica datos y genera un mensaje se ejecuta con Outbox en una transacción local. El consumidor confirma recepción al broker después de persistir su resultado local o, para pagos, la intención durable que será procesada por un ejecutor recuperable.

## Tratamiento de fallos

- Inventario insuficiente: Inventory publica `InventoryRejected`; Order cancela sin iniciar un pago.
- Pago rechazado de forma definitiva: Order solicita liberar la reserva y espera confirmación antes de cancelar.
- Pago incierto: Payment consulta el estado de la operación, mantiene la misma identidad idempotente y publica `PaymentPending`; Order conserva la reserva mientras se aplica una política de resolución acotada.
- Pago confirmado pero inventario no comprometido: se reintenta el compromiso si es recuperable; si resulta imposible, se coordina reembolso y liberación según el estado real de la reserva. No se cancela hasta confirmar las compensaciones, o se escala a revisión manual.
- Notificación fallida: se reintenta o deriva a DLQ sin revertir una orden confirmada.

Los mensajes tendrán `eventId`, `correlationId`, `causationId`, identificador de operación de negocio, versión de contrato y fecha. No transportarán credenciales ni datos de tarjeta. Payment recibirá una referencia segura a un medio de pago, protegida según las restricciones del proveedor.

No asumiría orden global ni entrega única de los mensajes. Cada consumidor debe validar las transiciones y deduplicar operaciones. La consulta de órdenes utiliza el estado local de Order Service para no depender de llamadas en cascada.
