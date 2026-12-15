# ADR-002 — Consistencia eventual mediante Saga orquestada y Outbox/Inbox

[Volver al registro de ADRs](../02-architecture-decision-records.md)

**Estado:** Propuesto. **Alcance:** procesamiento distribuido y garantías comerciales.

## Contexto

La persistencia de órdenes y publicación de eventos no es atómica; Pub/Sub puede redeliver mensajes y el proveedor de pagos puede ejecutar una operación sin que llegue la respuesta. Cada contexto posee datos independientes.

## Alternativas

| Alternativa | Ventajas | Desventajas |
| --- | --- | --- |
| Cadena REST síncrona | Modelo inicial sencillo | Fallos en cascada, latencia acumulada, no resuelve atomicidad distribuida |
| Saga coreografiada | Menor dependencia de un coordinador explícito | Complejidad para identificar progreso, compensaciones y responsabilidad |
| Saga orquestada con Outbox/Inbox | Progreso durable, trazabilidad y recuperación explícita | Complejidad de estados, tareas de recuperación y contratos |
| Transacción distribuida 2PC | Atomicidad en participantes compatibles | Bloqueos y coordinación; proveedor externo y broker no participan en una misma transacción XA |

## Decisión

Order Worker coordina la Saga mediante comandos y eventos. Cada servicio persiste efectos locales y Outbox en una transacción. Los consumidores usan Inbox y restricciones de negocio, con operaciones externas idempotentes y reconciliables. La orden solo se confirma cuando el pago y el compromiso de stock están confirmados; una cancelación requiere compensaciones completas.

## Consecuencias

La orden puede permanecer temporalmente pendiente y requiere estados explícitos en la API. Se necesita operación permanente del Outbox, gestión de DLQ y reconciliación. El orquestador es una dependencia lógica, pero su estado es durable y sus instancias pueden escalar; no debe concentrar reglas de los otros contextos.

## Validación y reconsideración

Ejecutar pruebas de caída tras commit, redelivery, pago aplicado con respuesta perdida y fallo de compensación, según [4.9](../../04-persistence-concurrency-testing/09-critical-test-scenarios.md). Si crece considerablemente el número de flujos y timers, evaluar un motor de workflows durable antes de aumentar complejidad del coordinador propio. Mantener invariantes e idempotencia con cualquier alternativa.
