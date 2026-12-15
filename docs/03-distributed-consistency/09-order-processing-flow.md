# 3.9. Flujo de procesamiento de una orden y escenario de fallo del pago después de reservar inventario

[Volver a la actividad](README.md)

## Ejemplo de orden exitosa

Para ilustrar el flujo utilizaré la orden de la [actividad 2](../02-api-design/01-rest-endpoints-contracts.md): dos unidades de PRODUCT-001 por un total de CLP 49.980. Supongamos un stock inicial de diez unidades físicas y cero reservadas.

```mermaid
sequenceDiagram
    actor C as Cliente
    participant O as Order API / Worker
    participant B as Pub/Sub
    participant I as Inventory
    participant P as Payment
    participant X as Proveedor de pagos
    participant N as Notification
    C->>O: POST /api/v1/orders + Idempotency-Key
    Note over O: TX orden, idempotencia y Outbox
    O-->>C: 202 + Location
    O->>B: OrderCreated / ReserveInventory
    B->>I: ReserveInventory
    Note over I: TX Inbox, reserva, Outbox
    I->>B: InventoryReserved
    B->>O: InventoryReserved
    O->>B: ProcessPayment
    B->>P: ProcessPayment
    Note over P: TX Inbox e intención durable
    P->>X: Cobro idempotente
    X-->>P: Confirmación definitiva
    P->>B: PaymentSucceeded
    B->>O: PaymentSucceeded
    O->>B: CommitInventory
    B->>I: CommitInventory
    Note over I: TX compromiso y Outbox
    I->>B: InventoryCommitted
    B->>O: InventoryCommitted
    O->>B: OrderConfirmed
    B->>N: OrderConfirmed
    C->>O: GET /api/v1/orders/id
    O-->>C: CONFIRMED
```

Las flechas de publicación representan al relay Outbox de cada servicio. Los consumidores ACK después de sus commits locales; el consumidor de pagos confirma la intención durable antes de que el ejecutor invoque al proveedor.

| Hito | Orden | Stock físico | Reservado | Disponible | Cobro neto |
| --- | --- | ---: | ---: | ---: | ---: |
| Aceptación | PENDING_INVENTORY | 10 | 0 | 10 | 0 |
| Reserva | PENDING_PAYMENT | 10 | 2 | 8 | 0 |
| Pago confirmado | PENDING_STOCK_COMMIT | 10 | 2 | 8 | 49.980 |
| Compromiso definitivo | CONFIRMED | 8 | 0 | 8 | 49.980 |

La disponibilidad es `on_hand - reserved`. Los estados de Order representan los hitos una vez recibidos sus eventos, no una lectura global instantánea.

## Escenario A: pago rechazado después de la reserva

```mermaid
sequenceDiagram
    participant O as Order Worker
    participant B as Pub/Sub
    participant I as Inventory
    participant P as Payment
    participant X as Proveedor
    Note over O,I: Inventario ya reservado
    O->>B: ProcessPayment
    B->>P: ProcessPayment
    P->>X: Cobrar con clave estable
    X-->>P: Rechazo definitivo sin cobro
    P->>B: PaymentFailed
    B->>O: PaymentFailed
    Note over O: TX: COMPENSATING + Outbox
    O->>B: ReleaseInventory
    B->>I: ReleaseInventory
    Note over I: TX: liberar una sola vez
    I->>B: InventoryReleased
    B->>O: InventoryReleased
    Note over O: TX: CANCELLED + Outbox
    O->>B: OrderCancelled
```

| Hito | Orden | Físico | Reservado | Disponible | Cobro neto |
| --- | --- | ---: | ---: | ---: | ---: |
| Inventario reservado | PENDING_PAYMENT | 10 | 2 | 8 | 0 |
| Rechazo confirmado | COMPENSATING | 10 | 2 | 8 | 0 |
| Liberación confirmada | CANCELLED | 10 | 0 | 10 | 0 |

Si Inventory no está disponible al liberar la reserva, la orden continúa `COMPENSATING`. El comando se reprocesa con la misma identidad comercial. Una entrega duplicada de `ReleaseInventory` no vuelve a incrementar la disponibilidad. El cliente consulta el progreso a través de la API local, sin provocar otro pago.

## Escenario B: timeout con resultado desconocido

El proveedor puede haber cobrado antes de que expire la conexión. Payment conserva la intención, publica `PaymentPending` y consulta el estado de la operación. Order pasa a `PAYMENT_UNKNOWN`, manteniendo las dos unidades reservadas.

| Resultado de reconciliación | Acción |
| --- | --- |
| Pago exitoso | `PaymentSucceeded`, compromiso de inventario y confirmación |
| Rechazo definitivo sin cobro | `PaymentFailed`, liberación y cancelación |
| Sigue pendiente | Reprogramar reconciliación con backoff, sin duplicar cobro |
| No puede determinarse dentro del plazo | `MANUAL_REVIEW`, alerta y revisión con proveedor |

No se debe liberar inventario ni marcar la orden cancelada únicamente por un timeout. Si un cobro tardío aparece cuando ya se inició una compensación autorizada, se reconcilia y, si corresponde, se ejecuta un reembolso idempotente. No se ignora el efecto financiero.

## Escenario C: cobro exitoso y compromiso de inventario fallido

Se utiliza `PENDING_STOCK_COMMIT` mientras se recupera `CommitInventory`. Si se verifica que el compromiso no puede completarse, la Saga inicia la compensación financiera y libera la reserva cuando corresponda. Si el resultado del compromiso es desconocido, se comprueba primero el estado real de Inventory.

Solo después de confirmar el reembolso y la ausencia de inventario comprometido o reservado se transiciona a `CANCELLED`. Si alguna compensación es incierta, se conserva su identidad y estado durable hasta resolverla.

## Criterios de aceptación del flujo

- Un reintento de POST con la misma clave no crea otra orden.
- Una reentrega de ReserveInventory no produce otra reserva ni sobreventa.
- Un fallo después del cobro y antes del commit local de Payment se recupera consultando la operación original.
- Una caída del broker no pierde una orden aceptada ni sus mensajes Outbox.
- Una orden solo alcanza CONFIRMED si pago e inventario están confirmados.
- Una orden solo alcanza CANCELLED cuando los efectos pendientes se han resuelto.
- Es posible reconstruir el recorrido completo utilizando `orderId` y la evidencia de cada transición.

Estos criterios serán comprobados mediante las pruebas propuestas en la actividad 4; no se consideran verificados por el mero hecho de documentarlos.
