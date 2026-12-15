# 3.8. Manejo de estados de la orden y trazabilidad de cada transición

[Volver a la actividad](README.md)

## Máquina de estados

Mantengo los estados públicos establecidos en el [contrato OpenAPI](../../contracts/openapi/order-api-v1.yaml). El estado de la orden representa el resultado coordinado de negocio, mientras que los estados de inventario y pago reflejan la última evidencia válida de cada contexto. `RESTORED` representa una restitución excepcional de stock previamente comprometido, respaldada por un movimiento administrativo durable; no es equivalente a `RELEASED`.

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

Las transiciones desde revisión manual no son arbitrarias: requieren evidencia verificada y validaciones del dominio. `MANUAL_REVIEW` preserva el paso anterior, operaciones pendientes y motivo; no detiene la reconciliación automática de resultados externos seguros. Una reanudación del paso original puede autorizarse con el mismo identificador de operación cuando sea seguro.

| Estado | Significado |
| --- | --- |
| PENDING_INVENTORY | Orden aceptada, reserva aún no confirmada |
| PENDING_PAYMENT | Reserva confirmada, cobro no resuelto |
| PAYMENT_UNKNOWN | No se puede afirmar todavía si el proveedor ejecutó el cobro |
| PENDING_STOCK_COMMIT | Pago exitoso, compromiso de inventario pendiente |
| CONFIRMED | Pago exitoso y stock comprometido |
| COMPENSATING | Acciones de reversión comercial pendientes |
| CANCELLED | No existen efectos comerciales netos pendientes |
| MANUAL_REVIEW | Inconsistencia, incertidumbre o deadline que requiere atención |

## Control de transiciones

El agregado Order expone métodos de intención y no un setter genérico de estado. El ejemplo utiliza pseudocódigo Java y asume que el manejador valida además Inbox y la operación esperada.

```java
void inventoryCommitted(InventoryCommitted event) {
    requireExpectedOperation(event.operationId());
    requireStatus(OrderStatus.PENDING_STOCK_COMMIT);
    requirePaymentStatus(PaymentStatus.SUCCEEDED);
    requireReservation(event.reservationId());
    inventoryStatus = InventoryStatus.COMMITTED;
    transitionTo(OrderStatus.CONFIRMED, event.eventId());
    raise(new OrderConfirmed(id, total));
}
```

El resultado se persiste junto al historial y al evento Outbox en la misma transacción. Si otro consumidor ya modificó la orden, el control optimista o bloqueo de fila obliga a reevaluar el resultado con el estado actualizado. La versión de la orden se incrementa con sus cambios confirmados; no se copia de la versión de un agregado Inventory o Payment.

## Historial durable y correlación

```sql
CREATE TABLE order_status_history (
    transition_id UUID PRIMARY KEY,
    order_id UUID NOT NULL REFERENCES orders(id),
    order_version BIGINT NOT NULL,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    reason_code TEXT NOT NULL,
    event_id UUID,
    operation_id TEXT,
    correlation_id UUID NOT NULL,
    causation_id UUID,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    trace_id TEXT,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (order_id, order_version)
);
```

El historial será append-only para las identidades ordinarias del runtime. Los eventos recibidos que no impliquen cambio de estado y las decisiones de replay se auditan separadamente. No se almacenan datos de tarjeta, tokens, secretos ni cuerpos completos de solicitudes sensibles.

| Identificador | Ejemplo | Uso |
| --- | --- | --- |
| orderId / correlationId | UUID de la orden | Investigación completa del proceso |
| eventId | UUID generado en Outbox | Identidad de mensaje |
| causationId | UUID del mensaje que originó el siguiente | Encadenamiento causal |
| operationId | `commit:<orderId>` | Identidad de operación comercial |
| traceId | W3C Trace Context | Diagnóstico de una ejecución distribuida |

Propagaría `traceparent` y, cuando exista, `tracestate` en los atributos del mensaje. Las ejecuciones asíncronas pueden crear spans enlazados a la operación causante; no asumiría una única traza abierta indefinidamente durante toda la Saga. Cloud Logging incorporará los identificadores de correlación en campos estructurados y Cloud Trace representará las interacciones técnicas.

Ejemplo de registro estructurado, sin información financiera sensible:

```json
{
  "severity": "INFO",
  "service": "order-worker",
  "event": "order.status.changed",
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "correlationId": "0195b5e0-0001-7000-8000-000000000001",
  "previousStatus": "PENDING_STOCK_COMMIT",
  "newStatus": "CONFIRMED",
  "orderVersion": 4,
  "reasonCode": "INVENTORY_COMMITTED"
}
```

Un proceso periódico detectará Sagas con deadlines vencidos, compensaciones abiertas y pagos inciertos. La investigación debe poder localizar el último resultado confirmado, la operación esperada, el servicio responsable y el identificador de la siguiente acción. No utilizaría `orderId` ni `eventId` como etiquetas de métricas de alta cardinalidad; se reservan para logs, trazas e historial.
