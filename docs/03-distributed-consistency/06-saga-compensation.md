# 3.6. Patrón Saga y acciones compensatorias ante fallos

[Volver a la actividad](README.md)

## Decisión: Saga orquestada

Utilizaría Order Worker como coordinador de la Saga. El dominio de órdenes determina el siguiente paso y el estado comercial; Inventory y Payment conservan autonomía sobre sus invariantes. No utilizaría transacciones distribuidas XA/2PC: además de aumentar el acoplamiento y la indisponibilidad, el proveedor externo de pagos no participa en la transacción PostgreSQL.

La coreografía pura es una alternativa razonable para flujos pequeños, pero en este caso prefiero una coordinación explícita porque existen acciones compensatorias, deadlines y resultados externos inciertos. El orquestador no es un proceso único en memoria: sus réplicas comparten el estado durable de la Saga y serializan transiciones por orden.

| Paso | Operación | Resultado esperado | Compensación |
| --- | --- | --- | --- |
| 1 | ReserveInventory | InventoryReserved | ReleaseInventory si la reserva sigue activa |
| 2 | ProcessPayment | PaymentSucceeded | RefundPayment si el cobro fue confirmado y debe revertirse |
| 3 | CommitInventory | InventoryCommitted | Movimiento compensatorio explícito si hubo compromiso y se necesita revertirlo |
| 4 | Confirmación local | OrderConfirmed | La cancelación posterior pertenece a otro caso de uso |

Cada resultado se procesa con Inbox, transición válida, actualización de Saga e historial y nuevo Outbox en una sola transacción local. El flujo normal no requiere llamadas síncronas de Order a Inventory ni Payment.

## Persistencia del coordinador

Mantendría una fila por orden con `saga_id`, `order_id`, `current_step`, `expected_operation_id`, `deadline_at`, `version`, `last_event_id` y estado de compensaciones. Las operaciones iniciadas y sus resultados se conservan en una tabla de pasos, con identidad única por operación. Así se puede recuperar una Saga tras un reinicio sin reconstruir el flujo a partir de memoria volátil.

Para serializar resultados concurrentes usaría un bloqueo de la fila de orden/Saga durante transacciones cortas o control optimista con versión y reintento acotado. Un comando generado por una transición tiene una identidad comercial estable, por ejemplo `commit:<orderId>`.

## Ejecución de pagos recuperable

El consumidor de `ProcessPayment` registra Inbox e intención de pago en la misma transacción. Después del commit confirma el mensaje a Pub/Sub. Un ejecutor independiente reclama intenciones durables y realiza las llamadas al proveedor fuera de la transacción.

```sql
CREATE TABLE payment_operations (
    operation_id TEXT PRIMARY KEY,
    payment_id UUID NOT NULL,
    order_id UUID NOT NULL,
    operation_type TEXT NOT NULL CHECK (operation_type IN ('CHARGE','REFUND')),
    provider_idempotency_key TEXT NOT NULL UNIQUE,
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency CHAR(3) NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('PENDING','IN_FLIGHT','UNKNOWN','SUCCEEDED','FAILED')),
    provider_reference TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    lease_until TIMESTAMPTZ,
    claim_token UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

La intención de cobro conserva una referencia segura a un medio de pago y un snapshot inmutable de importe y moneda en el modelo Payment. Para esta Saga existe una única operación `charge:<orderId>:1`; no se generan intentos comerciales nuevos automáticamente. Los reintentos técnicos mantienen la clave idempotente. El reembolso tiene otra identidad (`refund:<orderId>:1`) y referencia al cobro original.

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

Si vence el lease de una operación `IN_FLIGHT`, se recupera como incierta y se consulta al proveedor; no se presume que el cobro nunca salió. Las actualizaciones del ejecutor comprueban `claim_token` y estado actual. La consulta periódica (polling) al proveedor es el mecanismo inicial de reconciliación. Sus resultados concurrentes usan control de versión o bloqueo de fila y no permiten regresiones de un resultado definitivo a pendiente. Una respuesta contradictoria abre un caso de revisión, no una sobrescritura silenciosa.

## Compensaciones y límites

- Inventario rechazado: cancelar sin cobrar.
- Pago rechazado definitivamente: solicitar `ReleaseInventory` y esperar `InventoryReleased`.
- Pago incierto: conservar reserva, publicar `PaymentPending`, consultar el estado y escalar si se supera el plazo. No iniciar otro cobro ni liberar automáticamente una reserva asociada a un posible pago.
- Pago exitoso y fallo de compromiso de inventario: distinguir un error técnico de un rechazo definitivo. Reintentar el mismo `CommitInventory` si es recuperable. Si se desconoce si el compromiso ocurrió, reconciliar antes de compensar. Si es imposible comprometer y se confirma que el inventario sigue reservado o ya fue liberado, reembolsar el pago y liberar solo si procede. Si se descubre que se comprometió, confirmar la orden si el flujo sigue vigente o ejecutar un movimiento compensatorio autorizado cuando corresponda.
- Fallo de notificación: recuperar de manera independiente, sin revertir el negocio.

La Saga pasa a `CANCELLED` solamente cuando está confirmado que no existe un cobro neto pendiente y no queda inventario reservado ni comprometido para esa orden. Un reembolso pendiente, una liberación fallida o un resultado contradictorio mantienen `COMPENSATING` o `MANUAL_REVIEW`. El proceso de conciliación periódica consulta operaciones pendientes, renueva la política de reserva cuando sea posible y alerta por antigüedad.

Una compensación no es un rollback físico de todas las bases de datos. Es una nueva operación de negocio, con su propia identidad, posibles fallos, evidencias e invariantes. El proveedor de pagos determina cuándo un reembolso es definitivo; una solicitud aceptada pero todavía pendiente no equivale a devolución completada.

La expiración de reservas debe acordarse con negocio y proveedor. Un límite de espera operacional (por ejemplo 15 minutos para escalar un pago incierto) no autoriza por sí solo la liberación ni un nuevo cobro. Si la garantía de idempotencia externa no está disponible, la resolución de una operación incierta requiere intervención antes de ejecutar otro efecto financiero.

## Frontera de integración con el proveedor

La versión inicial no requiere webhooks: Payment Worker permanece privado y consulta operaciones pendientes mediante su API saliente y Cloud Scheduler. Se limita la frecuencia de consultas y se aplica backoff; una operación sin respuesta concluyente se escala a revisión manual. Si posteriormente se necesitan callbacks, desplegaría un adaptador HTTP separado detrás del balanceador, con ingress restringido al balanceador, validación de firma sobre el cuerpo original, ventana temporal y deduplicación del identificador del proveedor. El adaptador persiste la recepción durable y solo entonces responde exitosamente; el worker privado la procesa de forma idempotente. El endpoint público no tendrá rutas de procesamiento interno ni acceso general a secretos o datos de pagos. La reconciliación por consulta seguirá disponible.

## Restitución excepcional de stock comprometido

`ReleaseInventory` únicamente revierte una reserva activa. Si se confirma un compromiso y la orden no puede completarse, se mantiene `MANUAL_REVIEW` (o `COMPENSATING` mientras haya operaciones pendientes). Antes de restituir, un operador autorizado comprueba que las unidades no hayan sido despachadas y que exista una obligación de cancelación verificada; si ya fueron despachadas, se gestiona una devolución bajo otro proceso de negocio. La restitución se define como operación administrativa fuera de los topics v1: Inventory ejecuta el movimiento local descrito en [3.3](03-consumer-idempotency.md). Order verifica el resultado durable mediante un procedimiento administrativo autorizado entre contextos, no mediante escritura directa en su base de datos. El historial de Order conserva la referencia al movimiento; la proyección puede utilizar `RESTORED` para representar restitución excepcional, sin alterar la semántica de `RELEASED`. Solo se permite `CANCELLED` cuando la restitución y el resultado financiero neto se han confirmado. No se amplía AsyncAPI v1 para automatizar esta excepción.
