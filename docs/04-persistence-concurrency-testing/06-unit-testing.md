# 4.6. Pruebas unitarias con JUnit 5 y Mockito

[Volver a la actividad](README.md)

La arquitectura hexagonal permite probar reglas de dominio y casos de uso sin levantar Spring, PostgreSQL ni Pub/Sub. Utilizaría JUnit Jupiter (JUnit 5) para assertions y pruebas parametrizadas, y Mockito para sustituir los puertos de salida. Seleccionaría una versión Spring Boot 3.x compatible con JUnit 5 y gestionaría las dependencias con el BOM correspondiente.

## Distribución de responsabilidades

| Unidad | Qué probaría |
| --- | --- |
| Order | Cantidades, importe, estados permitidos, condición de confirmación. |
| Inventory | Cálculo de disponibilidad, reserva y compromiso, liberación válida. |
| Payment | Clasificación del resultado, estados UNKNOWN, FAILED y SUCCEEDED, identidad de operación. |
| Casos de uso | Coordinación de puertos, idempotencia, decisiones de Saga y eventos generados. |
| Adaptadores | Mapeo REST, validación, conversión de contratos y clasificación de errores del proveedor. |

Probaría el dominio con objetos reales, sin mocks de agregados o value objects. Los mocks son útiles en los puertos para aislar dependencias, no para simular la propia regla que se pretende verificar.

## Ejemplo: recepción repetida de una reserva

Fragmento ilustrativo; los nombres de los puertos representan la implementación propuesta en la [actividad 3](../03-distributed-consistency/03-consumer-idempotency.md).

```java
@ExtendWith(MockitoExtension.class)
class ReserveInventoryHandlerTest {
    @Mock InboxPort inbox;
    @Mock ReservationPort reservations;
    @Mock OutboxPort outbox;
    @InjectMocks ReserveInventoryHandler handler;

    @Test
    void duplicateDeliveryDoesNotRepeatBusinessEffect() {
        var command = Fixtures.reserveInventory();
        when(inbox.tryRegister("inventory-reservation", command.eventId()))
            .thenReturn(false);

        handler.handle(command);

        verify(inbox).tryRegister("inventory-reservation", command.eventId());
        verifyNoInteractions(reservations, outbox);
    }

    @Test
    void newReservationProducesResultEvent() {
        var command = Fixtures.reserveInventory();
        var result = Fixtures.newReservedResult(command);
        when(inbox.tryRegister("inventory-reservation", command.eventId()))
            .thenReturn(true);
        when(reservations.reserveOnce(command)).thenReturn(result);

        handler.handle(command);

        verify(reservations).reserveOnce(command);
        verify(outbox).append(argThat(message ->
            message != null && message.type().equals("InventoryReserved")
                && message.correlationId().equals(command.orderId())));
    }
}
```

Las fixtures construyen comandos y resultados válidos y reproducibles; el nombre de tipo se adaptará a la representación contractual del envelope. El caso exitoso verifica un evento de resultado, mientras el duplicado no repite ningún efecto. Una prueba unitaria de este tipo no demuestra que Inbox y stock sean atómicos: eso corresponde a una prueba con PostgreSQL real.

## Ejemplo: invariante de confirmación

```java
@Test
void paymentSucceededDoesNotConfirmOrderBeforeInventoryCommit() {
    var order = Fixtures.orderAwaitingPayment();

    order.paymentSucceeded(Fixtures.expectedPaymentSucceeded(order));

    assertEquals(OrderStatus.PENDING_STOCK_COMMIT, order.status());
    assertTrue(order.pendingCommands().stream()
        .anyMatch(command -> command instanceof CommitInventory));
    assertFalse(order.domainEvents().stream()
        .anyMatch(event -> event instanceof OrderConfirmed));
}
```

Este ejemplo conceptual prueba una regla de la Saga. Si los comandos se producen en el caso de uso y no en el agregado, separaría la assertion de estado (dominio) de la assertion de publicación (handler).

Aplicaría pruebas parametrizadas de transiciones legales e ilegales, estados de pago, límites monetarios y validaciones de entradas. Inyectaría `Clock` en el código que depende del tiempo para evitar sleeps y resultados no deterministas; usaría un reloj de prueba para expiraciones de negocio. Las pruebas de leases SQL usarán tiempo de PostgreSQL o timestamps vencidos preparados explícitamente.

## Ejecución en CI

Surefire ejecutará las pruebas `*Test` en cada pull request. Verificaría cobertura con JaCoCo y reglas de dependencias con ArchUnit, priorizando ramas y reglas críticas por encima de un porcentaje global arbitrario. No utilizaría la cobertura como evidencia de corrección: el valor está en que los escenarios detecten regresiones relevantes.
