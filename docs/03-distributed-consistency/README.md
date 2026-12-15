# 03. Consistencia distribuida, eventos y resiliencia

[Volver al índice principal](../../README.md)

## Resumen

Consistencia de las operaciones distribuidas, publicación y consumo de eventos, procesamiento de pagos y recuperación ante fallos.

## Índice

1. [Transactional Outbox para garantizar la consistencia entre la persistencia de órdenes y la publicación de eventos](01-transactional-outbox.md)
2. [Google Cloud Pub/Sub y sus mecanismos de suscripción](02-pubsub-subscriptions.md)
3. [Idempotencia de consumidores](03-consumer-idempotency.md)
4. [Manejo de mensajes duplicados y entrega at-least-once](04-at-least-once.md)
5. [Dead Letter Queues y reprocesamiento controlado](05-dead-letter-reprocessing.md)
6. [Patrón Saga y acciones compensatorias ante fallos](06-saga-compensation.md)
7. [Circuit Breaker, Retry con backoff exponencial, Bulkhead y timeouts mediante Resilience4j](07-resilience4j.md)
8. [Manejo de estados de la orden y trazabilidad de cada transición](08-order-states-traceability.md)
9. [Flujo de procesamiento de una orden y escenario de fallo del pago después de reservar inventario](09-order-processing-flow.md)
