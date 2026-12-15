# 1.2. ¿Qué bounded contexts identificarías y cómo aplicarías principios de DDD?

[Volver a la actividad](README.md)

## DDD estratégico

Utilizaría Domain-Driven Design para definir modelos independientes y un lenguaje ubicuo dentro de cada contexto. El mismo concepto puede tener significados distintos: una orden confirmada no es equivalente a un pago exitoso ni a una reserva de inventario.

| Bounded context | Conceptos del lenguaje ubicuo | Invariantes principales |
| --- | --- | --- |
| Order Management | Order, OrderItem, OrderStatus, OrderTotal | Una orden aceptada tiene ítems válidos y un importe autorizado. Solo puede confirmarse después del pago y del compromiso de inventario. |
| Inventory Management | StockItem, Reservation, Allocation | El stock disponible nunca es negativo. Una operación de reserva no puede descontar existencias dos veces. |
| Payment Processing | Payment, PaymentAttempt, Refund, ProviderReference | Un reintento técnico no crea un nuevo cobro. Un reembolso no puede exceder el importe efectivamente cobrado. |
| Notification | Notification, DeliveryAttempt, Channel | Un cambio de estado no genera múltiples intenciones de notificación equivalentes. Su fallo no revierte la orden. |

Consideraría Order Management como el contexto central de coordinación de esta plataforma, Inventory y Payment como capacidades de negocio relacionadas y Notification como contexto de soporte. La clasificación definitiva en core, supporting y generic subdomains depende de la estrategia comercial de la compañía, que no está detallada en el escenario.

## Context map

```mermaid
flowchart LR
    O[Order Management] -->|Comandos de reserva y compromiso| I[Inventory Management]
    I -->|Hechos de inventario| O
    O -->|Comandos de cobro y reembolso| P[Payment Processing]
    P -->|Hechos de pago| O
    O -->|Eventos publicados| N[Notification]
    P --- A[Anti-Corruption Layer]
    A --- X[Modelo del proveedor externo]
```

Los contextos colaboran mediante un Published Language: contratos versionados de API y mensajes de integración. No compartiría entidades JPA o modelos de dominio como biblioteca común. Payment Service implementará una Anti-Corruption Layer para traducir estados, errores y referencias del proveedor a su propio lenguaje de negocio.

## DDD táctico

- **Agregados:** `Order` controla las transiciones de la orden y sus ítems; `StockItem` protege cantidades por SKU; `Reservation` controla la vida de la reserva; `Payment` controla los intentos comerciales y reembolsos. Las reservas multi-SKU requieren una transacción local de Inventory que proteja todos los recursos afectados.
- **Value Objects:** `Money`, `Sku`, `Quantity`, `OrderId` y `PaymentReference`. Por ejemplo, Money utiliza `BigDecimal` o unidades monetarias menores enteras, nunca `double`.
- **Repositories:** interfaces orientadas al dominio o a los casos de uso, con adaptadores PostgreSQL.
- **Domain Events:** hechos internos como `OrderCreated` o `InventoryReserved`. Un adaptador los transforma en eventos de integración, evitando exponer el modelo interno.
- **Application Services:** coordinan casos de uso, transacciones y Saga; las reglas e invariantes permanecen en el dominio.

Ejemplo conceptual en Java 21:

```java
public void confirm() {
    if (status != OrderStatus.PENDING_STOCK_COMMIT
            || paymentStatus != PaymentStatus.SUCCEEDED
            || inventoryStatus != InventoryStatus.COMMITTED) {
        throw new InvalidOrderTransitionException();
    }
    status = OrderStatus.CONFIRMED;
}
```

Los estados de pago e inventario de `Order` representan conocimiento local derivado de eventos válidos, no acceso directo a datos de otros contextos. La aplicación debe verificar la identidad de la operación esperada y proteger las transiciones concurrentes, por ejemplo mediante optimistic locking y deduplicación transaccional.

El dominio define qué puede suceder; la infraestructura garantiza que las decisiones queden persistidas y que puedan comunicarse confiablemente.
