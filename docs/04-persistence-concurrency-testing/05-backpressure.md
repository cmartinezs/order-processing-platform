# 4.5. Manejo de backpressure cuando corresponda

[Volver a la actividad](README.md)

El procesamiento asíncrono desacopla velocidades entre productores y consumidores, pero no crea capacidad ilimitada. Aplicaría regulación en el ingreso, en el consumo, en el acceso a la base y en las operaciones externas. Pub/Sub absorbe picos temporales; un backlog creciente de forma sostenida indica que la tasa de llegada supera la capacidad de servicio.

```mermaid
flowchart LR
    C[Cliente] --> A[Admisión Order API]
    A --> D[(Orders DB + Outbox)]
    D --> P[Publicador con lotes limitados]
    P --> B[Pub/Sub]
    B --> W[Worker push con concurrencia limitada]
    W --> I[(Inbox + intención durable)]
    I --> E[Ejecutor limitado]
    E --> X[Proveedor externo]
    M[Monitoreo de capacidad] -.-> A
    M -.-> W
    M -.-> E
```

| Punto de control | Estrategia inicial |
| --- | --- |
| REST | Límites por cliente, tamaño de payload y admisión concurrente. 429 ante cuota excedida; 503 ante incapacidad temporal, con Retry-After cuando sea estimable. |
| Cloud Run | Concurrencia HTTP y máximo de instancias ajustados al pool y CPU. |
| Pub/Sub push | Confirmación tras commit; respuesta no exitosa ante fallo técnico o falta de capacidad, para permitir redelivery. |
| Outbox | Lotes pequeños y limitados por permisos disponibles; no reclamar más trabajo del que se puede ejecutar antes del lease. |
| Payment | Bulkhead de la actividad 3, límite de instancias, cuotas y reprogramación durable. |
| PostgreSQL | HikariCP acotado, transacciones cortas y límites de espera. |

En suscripciones push, Pub/Sub controla su ritmo en función de las respuestas y latencias del endpoint; no utilizaría parámetros de flow control de un cliente pull para configurar push. Si en el futuro se adopta pull, limitaría mensajes y bytes pendientes por suscriptor y ajustaría ack deadlines al trabajo. En ambos modelos evitaría confirmar un mensaje antes de persistir su efecto o intención durable.

## Política de saturación

Como hipótesis inicial, un semáforo de admisión de Order API con ocho permisos puede limitar las operaciones de escritura simultáneas por instancia. La concurrencia HTTP puede ser mayor para atender lecturas y validaciones rápidas, pero el presupuesto compartido de conexiones sigue siendo obligatorio. Los límites no garantizan capacidad global por cliente; una cuota estricta requiere un control coordinado.

Cuando el pool o el executor estén saturados, devolvería rechazo temporal antes de acumular colas de memoria ilimitadas. Un cliente que reintenta preserva `Idempotency-Key`. Una orden ya aceptada jamás se descarta para aliviar presión: permanece durable en Outbox o Saga y continúa cuando se recupera capacidad. Las compensaciones y reconciliaciones tendrán una cuota reservada para evitar que nuevos cobros bloqueen la recuperación.

La estrategia de control considera el efecto de reintentos y DLQ: saturación persistente puede agotar intentos de entrega aunque el mensaje sea válido. Alertaría temprano y reduciría admisión o ajustaría capacidad; los mensajes enviados a DLQ por esta causa siguen el [reprocesamiento controlado](../03-distributed-consistency/05-dead-letter-reprocessing.md).

## Medición

Monitorearía la edad del mensaje no confirmado más antiguo, número de mensajes pendientes, edad de Outbox, espera del pool, saturación de Bulkhead, tasa de 429/503 y tiempo de procesamiento completo. Los límites se ajustarán con una prueba de carga escalonada y otra de degradación del proveedor. Debe mantenerse estable la latencia de aceptación mientras haya capacidad durable; si el backlog excede el presupuesto acordado, se restringe nueva admisión de forma explícita.

Ejemplo de cálculo: si entran 120 órdenes/s y el procesamiento efectivo es 100 órdenes/s durante 60 segundos, se acumulan aproximadamente 1.200 órdenes. Si después la llegada baja a 80/s, la capacidad neta de drenaje es 20/s y se requieren unos 60 segundos para recuperar el backlog, sin contar reintentos. Esto demuestra por qué el escalado se evalúa junto al tiempo de recuperación.

Referencia: [Pub/Sub — Push subscriptions](https://docs.cloud.google.com/pubsub/docs/push).
