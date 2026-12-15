# 3.3. Idempotencia de consumidores

[Volver a la actividad](README.md)

La recepción de mensajes repetidos es esperable. Implementaría dos niveles de protección: deduplicación del mensaje mediante Inbox y unicidad de la operación comercial. Ninguno sustituye al otro.

## Transactional Inbox

```sql
CREATE TABLE inbox_events (
    consumer_name TEXT NOT NULL,
    event_id UUID NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (consumer_name, event_id)
);

INSERT INTO inbox_events (consumer_name, event_id)
VALUES (:consumer_name, :event_id)
ON CONFLICT DO NOTHING;
```

El adaptador de persistencia comprueba el número de filas afectadas. La inserción y las modificaciones de negocio deben compartir la misma transacción; de otro modo podría quedar un mensaje registrado como procesado sin haber ejecutado su efecto.

```java
// Pseudocódigo del caso de uso. El decorador transaccional
// de Spring ejecuta handle() dentro de una transacción local.
void handle(ReserveInventory command) {
    if (!inbox.tryRegister("inventory-reservation", command.eventId())) {
        return;
    }
    var result = reservations.reserveOnce(command);
    if (result.isNew()) {
        outbox.append(IntegrationMessage.from(result, command));
    }
}
```

`reserveOnce` recupera el resultado persistido para una operación ya ejecutada; si se recibe la misma identidad comercial con datos diferentes, lo trata como conflicto de protocolo y no vuelve a reservar. En un reprocesamiento de transporte se conserva la publicación original; no se crea un evento de resultado nuevo sin necesidad.

El endpoint push devuelve `204` solamente después de que el decorador transaccional haya confirmado la transacción. Si ocurre una excepción técnica, no se confirma la recepción; Inbox, efecto y Outbox se revierten juntos. Una falta de stock es un resultado de negocio persistido, no un fallo técnico que deba reintentarse indefinidamente.

## Reserva de inventario y concurrencia

Para esta propuesta existe una reserva lógica por orden, con sus respectivas líneas. La operación almacena el fingerprint de cantidades y SKU para comprobar su identidad.

```sql
CREATE TABLE inventory_reservations (
    reservation_id UUID PRIMARY KEY,
    order_id UUID NOT NULL UNIQUE,
    operation_id TEXT NOT NULL UNIQUE,
    request_hash BYTEA NOT NULL,
    status TEXT NOT NULL CHECK (status IN
        ('PENDING','RESERVED','REJECTED','COMMITTED','RELEASED'))
);

CREATE TABLE inventory_stock (
    sku TEXT PRIMARY KEY,
    on_hand BIGINT NOT NULL CHECK (on_hand >= 0),
    reserved BIGINT NOT NULL CHECK (reserved >= 0 AND reserved <= on_hand)
);

CREATE TABLE reservation_lines (
    reservation_id UUID REFERENCES inventory_reservations(reservation_id),
    sku TEXT REFERENCES inventory_stock(sku),
    quantity BIGINT NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (reservation_id, sku)
);
```

Para reservar, reclamo primero `order_id` con `INSERT ... ON CONFLICT DO NOTHING`. Si existe, comparo el fingerprint y recupero el resultado anterior. Para una reserva nueva, bloqueo todas las filas de stock requeridas en orden determinista por SKU mediante `SELECT ... FOR UPDATE`, valido que existan y que tengan disponibilidad suficiente, y solo entonces actualizo las cantidades. Si alguna línea no es reservable, persisto el resultado `REJECTED` sin alterar stock y publico `InventoryRejected`.

Una actualización individual utiliza una condición defensiva:

```sql
UPDATE inventory_stock
SET reserved = reserved + :quantity
WHERE sku = :sku AND on_hand - reserved >= :quantity;
```

Todas las líneas, la reserva, Inbox y Outbox se confirman juntas. Si una actualización falla inesperadamente, se revierte la transacción y se reintenta; no se confirma una reserva parcial.

Para liberar o comprometer, bloqueo la reserva y verifico su estado antes de modificar el stock. `RESERVED -> RELEASED` reduce `reserved`; `RESERVED -> COMMITTED` reduce tanto `reserved` como `on_hand`. Ambas operaciones se aplican una sola vez. Un comando duplicado no altera nuevamente los contadores; si la reserva ya está comprometida, no se permite una liberación ordinaria: debe existir un movimiento compensatorio explícito según la política de negocio.

## Operaciones externas

Para Payment, Inbox protege la creación de la intención de pago; no convierte una llamada HTTP externa en una transacción ACID. La intención utiliza una identidad única de operación (`charge:<orderId>:1`), una clave estable para el proveedor y un estado durable. El ejecutor recupera y reconcilia el resultado antes de iniciar otro cobro. Ver [Saga y compensaciones](06-saga-compensation.md).

Notification aplica el mismo principio mediante una intención durable por evento, canal y destinatario. Si el proveedor de notificaciones no ofrece idempotencia, no prometería ausencia absoluta de duplicados externos en el caso de una respuesta perdida.

## Validación propuesta

- Entregar dos veces el mismo evento, incluyendo entregas simultáneas: una reserva y un único cambio de stock.
- Entregar eventos distintos con la misma operación: mismo resultado comercial, sin nuevo descuento.
- Ejecutar dos órdenes que compiten por la última unidad: solo una reserva se confirma.
- Forzar rollback después de registrar Inbox: la siguiente entrega debe poder ejecutar el caso de uso.

Estos escenarios se desarrollarán como pruebas de integración con PostgreSQL real en la actividad 4.

## Restitución excepcional de un compromiso

No reutilizaría `ReleaseInventory` sobre una reserva `COMMITTED`. Un caso administrativo autorizado, identificado por `restore:<reservationId>` y vinculado al expediente de incidente, valida que no hubo despacho y que procede restituir todas las líneas comprometidas. En una transacción local se bloquea la reserva y las filas de stock en orden por SKU; se inserta un movimiento de restitución con `UNIQUE(reservation_id, movement_type)` e identidad de operación única, se incrementa `on_hand` por las cantidades originales y se conserva `reserved` sin modificaciones. Se registra actor, aprobación, motivo, cantidades, fecha y resultado. La reserva histórica permanece `COMMITTED`; el movimiento asociado acredita que su efecto neto fue revertido. Un segundo intento con la misma identidad recupera el resultado original sin incrementar stock; un intento con parámetros distintos se rechaza. Si falla cualquier paso, se revierte todo. Order obtiene el comprobante por una operación administrativa autorizada de Inventory y actualiza su propia proyección a `RESTORED`, con historial y evidencia; no se modifican datos de otro contexto. Esta excepción requiere aprobación y verificación de ausencia de despacho; no se automatiza dentro de los contratos de eventos v1.
