# ADR-003 — PostgreSQL por contexto y concurrencia bloqueante controlada

[Volver al registro de ADRs](../02-architecture-decision-records.md)

**Estado:** Propuesto. **Alcance:** persistencia y modelo de ejecución.

## Contexto

Java 21, Spring Data JPA y PostgreSQL son requisitos. Las operaciones de reserva y deduplicación necesitan restricciones fuertes. No existe evidencia de necesidad de un modelo reactivo completo.

## Alternativas

| Alternativa | Ventajas | Desventajas |
| --- | --- | --- |
| Spring MVC + platform threads | Modelo conocido, interoperable con JPA | Mayor costo por hilo bloqueado, pools de ejecución acotados |
| Spring MVC + Virtual Threads | Mantiene programación imperativa y facilita concurrencia I/O | No aumenta capacidad de SQL o proveedores; pinning en Java 21 y límites requieren medición |
| WebFlux + R2DBC | Modelo no bloqueante de extremo a extremo | Cambia acceso a datos y modelo de programación; no aprovecha directamente JPA |
| Base de datos compartida entre contextos | Consultas y joins sencillos | Acoplamiento de esquemas y despliegues; rompe propiedad de datos |

## Decisión

Spring MVC con Virtual Threads y JPA como opción inicial. Cada contexto tendrá base lógica y rol propios, pudiendo compartir una instancia regional Cloud SQL inicialmente. HikariCP, límites de instancias, bulkheads y admisión se dimensionarán conjuntamente. Flyway gestionará migraciones compatibles mediante un job separado.

## Consecuencias

Se preserva consistencia ACID local y un modelo de programación sencillo. La instancia física compartida constituye un dominio de fallo y capacidad común. No se permiten joins entre contextos. La ejecución concurrente requiere restricciones SQL, locks donde corresponda y transacciones cortas.

## Validación y reconsideración

Verificar concurrencia con Testcontainers, perfilar pinning y saturación del pool, medir latencias y recuperación de backlog. Evaluar instancias SQL independientes si se requiere aislamiento adicional y un modelo reactivo solo si mediciones justifican el costo de evolución. Consultar [4.3](../../04-persistence-concurrency-testing/03-hikaricp-connections.md) y [4.4](../../04-persistence-concurrency-testing/04-concurrency-model.md).
