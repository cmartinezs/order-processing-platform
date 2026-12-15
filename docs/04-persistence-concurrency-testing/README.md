# 04. Persistencia, concurrencia y pruebas (10 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Utilizaría Spring Data JPA y PostgreSQL para persistir agregados y controlar transacciones locales, complementados con SQL explícito para las operaciones que requieren garantías de concurrencia. Cada contexto mantiene sus datos bajo su propia autoridad. La coordinación distribuida sigue el modelo Saga, Outbox e Inbox de la [actividad 3](../03-distributed-consistency/README.md).

El modelo de ejecución inicial será Spring MVC con Java 21 y virtual threads, sujeto a pruebas comparativas. La capacidad de procesamiento estará limitada por los recursos reales: conexiones PostgreSQL, CPU, cuotas del proveedor y backlog, no por el número de threads disponibles.

La estrategia de pruebas combina JUnit 5, Mockito, Testcontainers, pruebas de contratos y escenarios de fallos distribuidos. Los ejemplos son diseños de pruebas a implementar; no constituyen resultados de una suite ejecutada.

## Índice

1. [Spring Data JPA y PostgreSQL](01-jpa-postgresql.md)
2. [Manejo de transacciones y consistencia de datos](02-transactions-consistency.md)
3. [Configuración de HikariCP y administración de conexiones](03-hikaricp-connections.md)
4. [Uso de Virtual Threads, CompletableFuture, @Async o WebFlux](04-concurrency-model.md)
5. [Manejo de backpressure](05-backpressure.md)
6. [Pruebas unitarias con JUnit 5 y Mockito](06-unit-testing.md)
7. [Pruebas de integración con Testcontainers sobre PostgreSQL](07-integration-testing.md)
8. [Contract testing entre microservicios](08-contract-testing.md)
9. [Escenarios críticos de prueba](09-critical-test-scenarios.md)

## Supuestos y criterios de implementación

- Spring Boot 3.4+ en una línea 3.x soportada y compatible con JUnit 5 y las integraciones seleccionadas; fijaría las versiones mediante BOM y pruebas de compatibilidad antes del build.
- PostgreSQL administrado en Cloud SQL regional. Una instancia física compartida inicialmente, con bases lógicas, roles y migraciones separados por contexto.
- No se dispone de métricas reales de carga. Pools, límites, deadlines y umbrales son hipótesis iniciales, no capacidades certificadas.
- Los ejemplos SQL y Java son fragmentos ilustrativos de la implementación propuesta, salvo que se indique explícitamente otra cosa.

La clave física de `orders` se establece como `id`. La columna `order_id` de tablas dependientes referencia `orders(id)`; esta convención aclara la diferencia de nomenclatura del ejemplo de historial de la actividad 3 y el de idempotencia de la actividad 2. El identificador de integración sigue siendo `orderId`.
