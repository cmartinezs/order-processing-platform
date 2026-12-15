# 03. Consistencia distribuida, eventos y resiliencia (15 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Propongo resolver las inconsistencias entre servicios mediante transacciones locales, Transactional Outbox, Transactional Inbox y una Saga orquestada persistente. El objetivo no es garantizar que cada mensaje viaje una sola vez, sino que los efectos comerciales sean únicos y recuperables incluso ante duplicados, reinicios y resultados externos inciertos.

Mantengo los [contratos de comunicación](../01-architecture/04-service-communication.md) y [estados de la API](../02-api-design/01-rest-endpoints-contracts.md). Una orden se confirma exclusivamente después del pago exitoso y el compromiso definitivo del inventario.

| Problema observado | Mecanismo principal | Evidencia esperada |
| --- | --- | --- |
| Orden sin evento | Outbox transaccional | Orden y mensaje se confirman juntos; backlog recuperable |
| Reserva duplicada | Inbox + identidad de negocio + actualización atómica | Una reserva y un único descuento de disponibilidad |
| Pago pendiente | Intención durable, clave idempotente y reconciliación | Resultado externo trazable; no se repite un cobro incierto |
| Latencia en cascada | Asincronía, aislamiento, límites y Resilience4j | Order API no espera al proveedor de pagos |
| Diagnóstico difícil | Historial de estados y correlación distribuida | Reconstrucción de la Saga por orderId |

## Supuestos específicos

- El proveedor de pagos permite recuperar el resultado por clave o referencia y ofrece idempotencia para cobros y reembolsos durante una ventana conocida. Si esa garantía no existe o expira, no se reintenta automáticamente una operación incierta.
- La reserva no expira unilateralmente mientras un pago pueda haber ocurrido. La política de negocio debe limitar el tiempo de incertidumbre y prever revisión manual.
- Se utiliza una única reserva por orden en el flujo inicial. Un nuevo checkout genera otra orden; no se reactiva una orden cancelada.
- Los tiempos, tamaños de lote y límites numéricos son parámetros iniciales, no mediciones de producción.

## Índice

1. [Transactional Outbox](01-transactional-outbox.md)
2. [Pub/Sub y suscripciones](02-pubsub-subscriptions.md)
3. [Idempotencia de consumidores](03-consumer-idempotency.md)
4. [Duplicados y entrega at-least-once](04-at-least-once.md)
5. [Dead Letter Queues y reprocesamiento](05-dead-letter-reprocessing.md)
6. [Saga y compensaciones](06-saga-compensation.md)
7. [Resiliencia con Resilience4j](07-resilience4j.md)
8. [Estados y trazabilidad](08-order-states-traceability.md)
9. [Flujo de procesamiento y fallo de pago](09-order-processing-flow.md)

## Artefacto técnico

- [Contrato AsyncAPI de comandos y eventos v1](../../contracts/asyncapi/order-processing-v1.yaml).

Los ejemplos de Java y SQL son propuestas de implementación. No representan pruebas ejecutadas ni una plataforma desplegada.

## Modelo de confiabilidad distribuida

### Publicación y consumo recuperables

```mermaid
sequenceDiagram
    participant A as Order API
    participant D as Orders DB
    participant W as Order Worker
    participant B as Pub/Sub
    A->>D: BEGIN
    A->>D: Orden + idempotencia + Outbox
    A->>D: COMMIT
    D-->>A: Confirmación
    Note over A: Responde 202
    W->>D: Reclamar lote y confirmar lease
    W->>B: Publicar evento con ID estable
    B-->>W: Confirmación del broker
    W->>D: Marcar PUBLISHED si conserva el lease
```

El commit de la transacción local incluye la orden o transición y su Outbox. El publicador reclama lotes con `FOR UPDATE SKIP LOCKED`, leases y un token de reclamación; publica fuera de la transacción y marca el resultado después de la confirmación del broker. Una caída tras publicar puede generar una nueva publicación del mismo evento. No se promete entrega exactamente una vez.

Los consumidores registran Inbox, efectos locales y mensajes de respuesta en una sola transacción. El ACK de Pub/Sub ocurre después del commit. La identidad estable del evento evita reentregas duplicadas y la identidad de operación comercial evita duplicados aunque lleguen mensajes distintos. Las reservas se protegen adicionalmente mediante restricciones únicas y actualizaciones atómicas de inventario.

### Topología de eventos y recuperación

```mermaid
flowchart LR
    O[Order Worker] --> IC[inventory.commands.v1]
    IC --> I[Inventory]
    I --> IE[inventory.events.v1]
    IE --> O
    O --> PC[payments.commands.v1]
    PC --> P[Payment]
    P --> PE[payments.events.v1]
    PE --> O
    O --> OE[orders.events.v1]
    OE --> N[Notification]
    OE -. futuro .-> A[Analytics]
```

Las suscripciones push autenticadas se configuran independientemente. Las garantías at-least-once obligan a tolerar duplicados; la modalidad exactly-once de Pub/Sub para pull no elimina la necesidad de idempotencia de negocio. No se presupone orden global entre topics. La Saga verifica la operación esperada y la transición válida.

```mermaid
flowchart TD
    A[Suscripción de negocio] --> B[Consumidor]
    B --> C{Resultado}
    C -->|Commit o duplicado| D[ACK]
    C -->|Fallo técnico| E[Redelivery y backoff]
    E -->|Intentos disponibles| A
    E -->|Límite aproximado| F[Dead-letter topic]
    F --> G[Diagnóstico y autorización]
    G --> H{Reprocesar mismo evento?}
    H -->|Sí| I[Replay dirigido e idempotente]
    I --> B
    H -->|No| J[Corrección o compensación explícita]
```

El replay conserva la identidad original, se realiza después de diagnosticar y corregir el problema y queda auditado. No se elimina Inbox para forzar una ejecución. Una corrección comercial requiere una nueva operación autorizada.

### Ciclo de vida y Saga

```mermaid
stateDiagram-v2
    [*] --> PENDING_INVENTORY
    PENDING_INVENTORY --> PENDING_PAYMENT: InventoryReserved
    PENDING_INVENTORY --> CANCELLED: InventoryRejected
    PENDING_PAYMENT --> PAYMENT_UNKNOWN: PaymentPending
    PENDING_PAYMENT --> PENDING_STOCK_COMMIT: PaymentSucceeded
    PAYMENT_UNKNOWN --> PENDING_STOCK_COMMIT: Pago confirmado
    PENDING_PAYMENT --> COMPENSATING: PaymentFailed definitivo
    PAYMENT_UNKNOWN --> COMPENSATING: No existe cobro confirmado y se resuelve incertidumbre
    PENDING_STOCK_COMMIT --> CONFIRMED: InventoryCommitted
    PENDING_STOCK_COMMIT --> COMPENSATING: Commit imposible y estado reconciliado
    COMPENSATING --> CANCELLED: Compensaciones completas
    PAYMENT_UNKNOWN --> MANUAL_REVIEW: Deadline excedido
    COMPENSATING --> MANUAL_REVIEW: Compensación no resuelta
    PENDING_INVENTORY --> MANUAL_REVIEW: Deadline excedido
    PENDING_PAYMENT --> MANUAL_REVIEW: Deadline excedido
    PENDING_STOCK_COMMIT --> MANUAL_REVIEW: Resultado incierto
    MANUAL_REVIEW --> PENDING_STOCK_COMMIT: Pago confirmado y reserva válida
    MANUAL_REVIEW --> PENDING_PAYMENT: Reserva confirmada sin pago iniciado
    MANUAL_REVIEW --> CONFIRMED: Pago e inventario comprometidos
    MANUAL_REVIEW --> COMPENSATING: Compensación autorizada
    MANUAL_REVIEW --> CANCELLED: Sin efectos pendientes comprobados
    CONFIRMED --> [*]
    CANCELLED --> [*]
```

La confirmación comercial exige dos evidencias: pago exitoso e inventario comprometido. Se persiste el paso actual, operación esperada, deadline, historial y compensaciones. Las transiciones y mensajes de salida se confirman juntos.

| Situación | Respuesta de la Saga |
| --- | --- |
| Inventario insuficiente | Cancelar sin cobrar |
| Pago rechazado definitivamente | Liberar reserva y esperar confirmación antes de cancelar |
| Pago de resultado desconocido | Mantener reserva, reconciliar con la misma identidad y escalar si vence el deadline |
| Pago exitoso, compromiso de inventario imposible | Reconciliar; reembolsar y liberar reserva activa. Si hubo compromiso, restitución administrativa autorizada fuera de la Saga v1 |
| Notificación fallida | Recuperar independientemente; no revertir la orden |

```mermaid
sequenceDiagram
    participant W as Payment Worker
    participant D as Payments DB
    participant X as Proveedor
    W->>D: Reclamar intención PENDING y marcar IN_FLIGHT
    D-->>W: Commit
    W->>X: Cobrar con clave idempotente K
    alt Respuesta definitiva
        X-->>W: Resultado confirmado
        W->>D: Resultado + Outbox, TX local
    else Timeout o caída
        Note over W,D: Intención durable, resultado incierto
        W->>D: UNKNOWN si conserva el lease
        W->>X: Consultar resultado de K
        X-->>W: Estado conocido o pendiente
        W->>D: Actualizar resultado y Outbox
    end
```

La llamada financiera ocurre fuera de una transacción SQL. El timeout no prueba ausencia de cobro. La intención durable, clave idempotente y consulta del proveedor permiten recuperar la operación sin un segundo cobro ciego. Los reembolsos también son operaciones durables e idempotentes.

### Resiliencia y diagnóstico

| Patrón | Aplicación |
| --- | --- |
| Circuit Breaker | Aislar una dependencia degradada sin convertir fallos técnicos en rechazos comerciales |
| Retry con backoff exponencial y jitter | Reintentar solo fallos transitorios seguros, con presupuesto acotado |
| Bulkhead | Limitar concurrencia por dependencia |
| Timeouts | Limitar conexión y respuesta; no asumir que cancelar un Future cancela un cobro |
| Correlación | `orderId`, `eventId`, `operationId`, `causationId` y contexto de traza |

Los reintentos de broker, cliente HTTP y Saga se coordinan para evitar amplificación. Las operaciones pendientes y compensaciones vencidas deben quedar visibles mediante métricas, alertas e historial durable.

La reconciliación inicial del proveedor se realiza mediante polling desde Payment Worker privado. Los callbacks externos son una extensión opcional. Si el stock ya fue comprometido, `ReleaseInventory` no es aplicable; la restitución excepcional tiene identidad, autorización, evidencia y controles de concurrencia propios, según [Saga y compensaciones](06-saga-compensation.md).
