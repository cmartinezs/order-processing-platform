# 4.7. Pruebas de integración con Testcontainers sobre PostgreSQL

[Volver a la actividad](README.md)

Utilizaría Testcontainers para ejecutar el mismo motor y major version de PostgreSQL que se seleccione para Cloud SQL. No sustituiría PostgreSQL por H2 en pruebas de concurrencia: los locks, `ON CONFLICT`, JSONB, constraints y niveles de aislamiento pueden comportarse de forma diferente.

## Dependencias y entorno

En Maven incorporaría `spring-boot-starter-test`, `spring-boot-testcontainers` y los módulos JUnit Jupiter y PostgreSQL de Testcontainers compatibles con el BOM seleccionado. Para la línea Testcontainers 1.x, corresponden a `org.testcontainers:junit-jupiter` y `org.testcontainers:postgresql`. Fijaría las versiones y la imagen por digest en CI. El tag `postgres:16` siguiente es ilustrativo y debe coincidir con el major elegido en producción.

```java
@SpringBootTest
@Testcontainers
class OrderAcceptanceIT {
    @Container
    @ServiceConnection
    static PostgreSQLContainer<?> postgres =
        new PostgreSQLContainer<>("postgres:16");

    @Autowired CreateOrderUseCase createOrder;
    @Autowired JdbcTemplate jdbc;

    // Las migraciones Flyway crean el esquema real.
}
```

`@ServiceConnection` configura los detalles de conexión del entorno de pruebas. Ejecutaría Flyway y `ddl-auto: validate`, igual que en producción. No anotaría estas pruebas de concurrencia con `@Transactional`: cada operación debe confirmar o revertir su propia transacción, y las consultas de assertions deben observar datos realmente confirmados. Prepararía fixtures únicas por prueba y limpiaría datos solo en bases de prueba.

## Ejemplo: dos solicitudes concurrentes con la misma identidad

Fragmento de una prueba de integración propuesta; presupone el puerto transaccional, fixtures válidas y el esquema de las actividades 2 y 3. La fixture genera un cliente, referencia comercial y clave únicos.

```java
@Test
void concurrentRetriesCreateOneOrderAndOneOutboxSet() throws Exception {
    var command = Fixtures.uniqueCreateOrderCommand();
    var ready = new CountDownLatch(2);
    var start = new CountDownLatch(1);
    try (var executor = Executors.newFixedThreadPool(2)) {
        Callable<OrderAcceptance> task = () -> {
            ready.countDown();
            if (!start.await(5, TimeUnit.SECONDS)) {
                throw new IllegalStateException("Start barrier timeout");
            }
            return createOrder.execute(command);
        };
        var first = executor.submit(task);
        var second = executor.submit(task);
        try {
            assertTrue(ready.await(5, TimeUnit.SECONDS));
        } finally {
            start.countDown();
        }
        var a = first.get(10, TimeUnit.SECONDS);
        var b = second.get(10, TimeUnit.SECONDS);
        assertEquals(a.orderId(), b.orderId());
        assertEquals(1L, jdbc.queryForObject("""
            SELECT count(*) FROM orders
            WHERE customer_id = ? AND client_order_reference = ?
            """, Long.class, command.customerId(), command.clientOrderReference()));
        assertEquals(2L, jdbc.queryForObject("""
            SELECT count(*) FROM outbox_events WHERE aggregate_id = ?
            """, Long.class, a.orderId()));
    }
}
```

Esta prueba se ejecutaría con publicadores y consumidores automáticos deshabilitados para observar el estado local sin interferencia. La barrera sincroniza el inicio, pero no garantiza por sí sola el interleaving de las sentencias SQL; complementaría con una prueba de locking determinista que retenga una transacción en un punto controlado hasta que la otra intente reclamar la clave, y repetiría con distintas planificaciones.

Para probar stock, dos transacciones independientes competirán por la última unidad. Se espera un resultado RESERVED y otro REJECTED, stock reservado igual a uno y un evento de resultado por orden. Para probar atomicidad, inyectaría una excepción después de persistir la orden o Inbox pero antes de completar Outbox, y comprobaría que ninguna modificación parcial quedó confirmada.

## Integración distribuida y fallos

- Emulador Pub/Sub para serialización, publicación y consumo local; verificar IAM, push autenticado, DLQ y políticas reales de entrega en un proyecto GCP de pruebas, porque el emulador no cubre todas las garantías administradas.
- WireMock o proveedor sandbox para simular cobro exitoso con respuesta perdida, rechazo definitivo, timeout y resultados de consulta repetidos o contradictorios. Si se habilita el adaptador opcional, añadir pruebas de firma, replay y webhook duplicado. El simulador mantendrá un ledger por clave idempotente para comprobar cobros netos.
- Fault injection para caída tras publicar y antes de marcar Outbox, y caída tras ejecutar un cobro y antes de persistir el resultado.
- Pruebas de migraciones desde la versión anterior y restauración en un entorno aislado.

Failsafe ejecutará `*IT` mediante `mvn verify`, con Docker disponible en CI y límites de tiempo de ejecución. Las pruebas que dependen de GCP real serán un stage separado, con cuentas de servicio de mínimo privilegio y recursos de pruebas, nunca productivos. Los resultados deberán incluir logs, versión de imagen, casos ejecutados y fallos. No se han ejecutado estas pruebas como parte de esta propuesta.

Referencias: [Spring Boot — Testcontainers](https://docs.spring.io/spring-boot/reference/testing/testcontainers.html), [Testcontainers PostgreSQL](https://java.testcontainers.org/modules/databases/postgres/).
