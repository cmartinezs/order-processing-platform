# 3.4. Manejo de mensajes duplicados y entrega at-least-once

[Volver a la actividad](README.md)

## Garantías y límites

Pub/Sub ofrece por defecto entrega al menos una vez, sin ordenamiento global. Una entrega puede repetirse porque se perdió el ACK, venció el deadline o se reinició el consumidor. Además, el publicador Outbox puede publicar nuevamente un evento cuyo envío anterior fue exitoso pero no pudo registrar esa confirmación.

Aunque se habilite exactly-once en una suscripción pull compatible, esa garantía de entrega tiene alcance regional y no cubre dos publicaciones distintas del mismo evento de negocio, ni los efectos externos que el consumidor realiza. La modalidad push elegida no ofrece exactly-once. Por tanto, mantendría Inbox e idempotencia comercial independientemente de la modalidad de suscripción.

| Identidad | Alcance | Uso |
| --- | --- | --- |
| Pub/Sub `messageId` | Publicación en el broker | Diagnóstico de entrega |
| `eventId` | Mensaje lógico del productor | Deduplicación Inbox |
| `operationId` | Operación comercial | Protección contra efectos duplicados |
| `orderId` / `correlationId` | Saga | Correlación de la orden |
| `aggregateVersion` | Agregado productor | Detección de estados obsoletos y secuencias |

```mermaid
sequenceDiagram
    participant B as Pub/Sub
    participant C as Inventory
    participant D as PostgreSQL
    B->>C: Evento E
    C->>D: Inbox E + reserva + Outbox
    D-->>C: COMMIT
    Note over B,C: ACK perdido
    B->>C: Reentrega de E
    C->>D: INSERT Inbox E ON CONFLICT
    D-->>C: Ya procesado
    C-->>B: 204 ACK
```

Un duplicado válido se confirma exitosamente. No se elimina el registro Inbox para permitir una nueva operación. El horizonte de retención de Inbox será al menos el de redelivery y replay autorizado; para operaciones comerciales críticas se mantienen restricciones únicas durante el período de vida y auditoría requerido, incluso si se purgan mensajes antiguos.

## Ordenamiento y mensajes tardíos

No habilitaría inicialmente ordering keys como requisito de corrección: la Saga persistente valida la operación esperada y cada agregado protege sus transiciones. Si se demuestra una necesidad de secuencia estricta dentro de un topic, habilitaría ordering keys por agregado, publicación desde una región coherente y una estrategia de relay que preserve la secuencia de ese agregado. Esto reduce paralelismo y puede producir bloqueo por clave cuando un mensaje falla.

El relay de la actividad 3.1 usa lotes concurrentes; por sí solo no garantiza orden de publicación. Tampoco existe orden total entre `inventory.events.v1` y `payments.events.v1`.

| Evento recibido | Acción |
| --- | --- |
| Ya registrado en Inbox | ACK sin repetir efecto |
| Resultado de la operación esperada | Aplicar transición y generar Outbox en una transacción |
| Resultado anterior ya aplicado | Registrar como obsoleto y confirmar si es semánticamente inocuo |
| Resultado válido pero prematuro | Persistir en una bandeja durable de eventos diferidos; confirmar recepción y procesar cuando exista el antecedente |
| Resultado contradictorio o efecto financiero tardío | Reconciliar; no descartar silenciosamente; escalar si no puede resolverse |
| Contrato inválido o error técnico | Política de error y DLQ |

La bandeja de diferidos tendrá unicidad por consumidor y `eventId`, payload, causa y deadline. Al recuperarlos, el caso de uso debe distinguir `RECEIVED` de `APPLIED` (por ejemplo, registrando la recepción en dicha bandeja y el efecto final en Inbox al procesarlo). No se marcará como aplicado un evento cuyo efecto todavía no ocurrió. La antigüedad de diferidos será monitorizada; las contradicciones se registran con evidencia y pasan a revisión si se agota su ventana.

El resultado esperado es una única ejecución efectiva de cada operación de negocio, dentro de los límites de las garantías locales y de los proveedores externos, no una afirmación de exactly-once global.

## Referencias

- [Pub/Sub: exactly-once delivery](https://docs.cloud.google.com/pubsub/docs/exactly-once-delivery).
- [Pub/Sub: ordenamiento](https://docs.cloud.google.com/pubsub/docs/ordering).
