# 4.4. Uso de Virtual Threads, CompletableFuture, @Async o WebFlux

[Volver a la actividad](README.md)

## Decisión inicial

Elegiría Spring MVC y Spring Data JPA con Java 21 y virtual threads. Las operaciones principales usan JDBC bloqueante y transacciones locales breves. Mantener el modelo imperativo facilita la comprensión, diagnóstico y coherencia de los límites transaccionales, mientras los virtual threads permiten atender múltiples operaciones de I/O con menor costo de threads de plataforma.

```yaml
spring:
  threads:
    virtual:
      enabled: true
  main:
    keep-alive: true
```

La propiedad `keep-alive` es relevante para procesos que dependen de tareas virtuales daemon. En Cloud Run no reemplaza la configuración de CPU, instancias mínimas y recuperación durable acordada en la actividad 1.

| Alternativa | Cuándo la utilizaría | Limitación |
| --- | --- | --- |
| Virtual Threads | REST MVC, JDBC y HTTP bloqueante con alta espera por I/O | No incrementan CPU, conexiones ni capacidad del proveedor. |
| CompletableFuture | Componer llamadas independientes o APIs asíncronas con executor explícito | Evitar common pool para I/O bloqueante; requiere deadlines y manejo de errores. |
| @Async | Tareas locales no críticas o trabajo recuperable a partir de una intención persistida | No garantiza durabilidad ni propaga automáticamente una transacción. |
| WebFlux | Streaming y cadenas completamente no bloqueantes con drivers reactivos | JPA/JDBC bloqueante en event loop degrada el sistema. |

No introduciría WebFlux en el camino de escritura por defecto. Si se demuestra una necesidad de streaming intensivo o conexiones de larga duración, evaluaría una aplicación reactiva con R2DBC y transacciones reactivas; envolver JPA en `Mono` no vuelve no bloqueante al driver. No paralelizaría las llamadas de inventario y pago: existe una dependencia de negocio entre ambas.

## Ejemplo de composición

Para operaciones de lectura independientes y no críticas, `CompletableFuture` permite componer resultados. El siguiente ejemplo supone un executor administrado y acotado por un mecanismo de admisión, y operaciones con timeouts propios:

```java
CompletableFuture<HealthSnapshot> database =
    CompletableFuture.supplyAsync(health::database, ioExecutor);
CompletableFuture<HealthSnapshot> provider =
    CompletableFuture.supplyAsync(health::provider, ioExecutor);

return database.thenCombine(provider, StatusSummary::new)
    .orTimeout(2, TimeUnit.SECONDS);
```

El ejemplo corresponde a diagnóstico administrativo, no a la consulta pública de una orden, que lee la proyección local. El timeout del Future no garantiza que la operación subyacente se detenga; cada cliente debe respetar sus propios límites. En producción evitaría sondeos frecuentes que presionen dependencias degradadas.

Usaría `@Async("boundedExecutor")` únicamente cuando exista una razón explícita para separar ejecución. Un executor de plataforma limitado es útil para CPU o para librerías que lo requieran. Con virtual threads limitaría el trabajo mediante semáforos/Bulkhead y lotes, en lugar de crear un pool de virtual threads como control de capacidad.

## Contexto transaccional y observabilidad

`EntityManager` no es thread-safe y las transacciones imperativas de Spring están asociadas al hilo. Cada tarea que realiza una transacción debe abrir su propio límite transaccional y recibir identificadores o DTO inmutables, no entidades JPA gestionadas por otro hilo. Propagaría contexto de tracing de forma explícita con instrumentación compatible; el contexto de seguridad no se debe trasladar sin revisar permisos y finalidad.

En Java 21 mediría pinning de carrier threads (por ejemplo con JFR) y evitaría bloqueos prolongados dentro de monitores `synchronized`. Compararía MVC con threads de plataforma frente a MVC con virtual threads usando la misma carga y los mismos límites de DB, CPU y proveedor. Evaluaría p95/p99, throughput, heap, CPU, espera de conexiones y estabilidad ante saturación. Si virtual threads no aportan valor medible o introducen incompatibilidades, conservaría el modelo tradicional.

Referencias: [Spring Boot — Virtual Threads](https://docs.spring.io/spring-boot/reference/features/spring-application.html), [Task Execution and Scheduling](https://docs.spring.io/spring-boot/3.5/reference/features/task-execution-and-scheduling.html), [JEP 444](https://openjdk.org/jeps/444).
