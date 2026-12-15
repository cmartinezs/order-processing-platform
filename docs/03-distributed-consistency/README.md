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
