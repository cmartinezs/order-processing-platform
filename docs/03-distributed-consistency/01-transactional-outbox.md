# 3.1. Transactional Outbox para garantizar la consistencia entre la persistencia de órdenes y la publicación de eventos

[Volver a la actividad](README.md)

## Problema y decisión

Guardar una orden en PostgreSQL y publicar su evento en Pub/Sub son operaciones independientes. Si el proceso cae después del commit y antes de publicar, la orden existe pero no comienza su procesamiento. Invertir el orden tampoco resuelve el problema: el consumidor podría recibir un evento sobre una orden que nunca se confirmó.

Persistiría la intención de publicación en una tabla Outbox perteneciente a la misma base de datos del servicio y dentro de la misma transacción que modifica el agregado. El broker queda fuera de esa transacción.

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

La unidad transaccional de creación ya definida en la [actividad 2](../02-api-design/06-request-idempotency.md) incluye la orden, la respuesta idempotente y los mensajes `OrderCreated` y `ReserveInventory`. El mismo patrón se aplica a cada transición posterior y a cada contexto productor.

## Modelo de persistencia

```sql
CREATE TABLE outbox_events (
    event_id UUID PRIMARY KEY,
    aggregate_id UUID NOT NULL,
    aggregate_version BIGINT NOT NULL,
    topic TEXT NOT NULL,
    message_type TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    envelope JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','PROCESSING','PUBLISHED','QUARANTINED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    lease_until TIMESTAMPTZ,
    claim_token UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ,
    last_error_code TEXT
);

CREATE INDEX idx_outbox_ready
ON outbox_events (next_attempt_at, created_at)
WHERE status IN ('PENDING','PROCESSING');
```

El envelope se construye una sola vez y conserva sus identificadores. No se genera un nuevo `eventId` al reintentar una publicación.

## Publicación concurrente

Utilizaría polling con lotes pequeños y reclamación transaccional mediante `FOR UPDATE SKIP LOCKED`, evitando que diferentes instancias procesen simultáneamente el mismo registro mientras el lease sea válido.

```sql
WITH candidates AS (
    SELECT event_id
    FROM outbox_events
    WHERE next_attempt_at <= now()
      AND (status = 'PENDING' OR
          (status = 'PROCESSING' AND lease_until <= now()))
    ORDER BY created_at, event_id
    LIMIT :batch_size
    FOR UPDATE SKIP LOCKED
)
UPDATE outbox_events e
SET status = 'PROCESSING',
    claim_token = :claim_token,
    lease_until = now() + interval '30 seconds',
    attempts = attempts + 1
FROM candidates c
WHERE e.event_id = c.event_id
RETURNING e.*;
```

Confirmaría la transacción de reclamación antes de acceder al broker. El tamaño del lote y la concurrencia de publicación deben permitir finalizar dentro del lease; si el procesamiento puede superar ese tiempo, se renueva de forma condicional.

Después de recibir la confirmación de Pub/Sub:

```sql
UPDATE outbox_events
SET status = 'PUBLISHED', published_at = now(),
    lease_until = NULL, claim_token = NULL
WHERE event_id = :event_id
  AND status = 'PROCESSING'
  AND claim_token = :claim_token;
```

Si la actualización afecta cero filas, el publicador perdió la propiedad del registro y no debe sobrescribir el resultado de otro. Un fallo transitorio programa `next_attempt_at` con backoff y jitter mediante una actualización igualmente condicionada por el token. Un error permanente de configuración o contrato deriva a `QUARANTINED` y genera una alerta; no se descarta la intención.

| Punto de fallo | Recuperación |
| --- | --- |
| Antes del commit local | Se revierten orden y Outbox. |
| Después del commit, antes de reclamar | Otro ciclo encuentra el registro pendiente. |
| Después de reclamar, antes de publicar | Se recupera al vencer el lease. |
| Después de publicar, antes de marcar | Puede publicarse otra vez; Inbox deduplica. |
| Broker indisponible | La intención permanece durable hasta recuperación. |

## Despliegue y operación

Los workers de cada contexto tendrán CPU disponible fuera de las solicitudes y un mínimo de una instancia activa en Cloud Run, como se define en la [arquitectura GCP](../01-architecture/05-gcp-components.md). No confiaría en un scheduler en una instancia que escala a cero. Cloud Scheduler complementa la recuperación periódica; los leases protegen ante reinicios y despliegues concurrentes.

Mediría cantidad de registros pendientes, antigüedad del más antiguo, intentos, latencia de publicación y registros en cuarentena. Los publicados se purgan en lotes según una política de retención que preserve la evidencia requerida. Si el backlog crece hasta comprometer almacenamiento o el objetivo de procesamiento, aplicaría control de admisión antes de aceptar más órdenes.

La garantía es persistencia atómica de la intención y publicación recuperable, condicionada a la recuperación de las dependencias y a una operación adecuada. No garantiza una publicación única ni una entrega instantánea. El paralelismo del relay tampoco garantiza orden por agregado; ver [ordenamiento y duplicados](04-at-least-once.md).

## Referencias

- [PostgreSQL: SELECT y SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html).
- [Cloud Run: facturación por instancia](https://docs.cloud.google.com/run/docs/configuring/billing-settings).
