# 1.3. ¿Cómo implementarías arquitectura hexagonal?

[Volver a la actividad](README.md)

Implementaría Ports and Adapters en cada microservicio para separar las reglas de negocio de los mecanismos de entrega, almacenamiento y comunicación. El núcleo no debe depender de Spring Web, JPA, Pub/Sub ni del SDK del proveedor de pagos.

```mermaid
flowchart TB
    REST[Adaptador REST] --> IN[Puertos de entrada]
    PUSH[Adaptador Pub/Sub push] --> IN
    JOB[Adaptador de tareas programadas] --> IN
    IN --> APP[Casos de uso y coordinación]
    APP --> D[Dominio: agregados, invariantes y eventos]
    APP --> OUT[Puertos de salida]
    JPA[Adaptador JPA] -. implementa .-> OUT
    OB[Adaptador Outbox] -. implementa .-> OUT
    HTTP[Adaptador HTTP externo] -. implementa .-> OUT
    JPA --> PG[(PostgreSQL)]
    OB --> PG
    HTTP --> EXT[Proveedor externo]
```

Las flechas hacia los puertos desde los adaptadores de salida representan dependencias de código; en ejecución, los casos de uso invocan las implementaciones inyectadas de esos puertos.

## Estructura de referencia

```text
com.company.orders
├── domain
│   ├── model
│   ├── event
│   └── exception
├── application
│   ├── port
│   │   ├── in
│   │   └── out
│   ├── usecase
│   └── saga
├── adapter
│   ├── in
│   │   ├── rest
│   │   └── messaging
│   └── out
│       ├── persistence
│       └── messaging
└── configuration
```

No es obligatorio crear un módulo Maven para cada paquete. Comenzaría con un módulo por microservicio y reglas de dependencias comprobadas con ArchUnit; separaría módulos si la complejidad lo requiere.

## Ejemplo de implementación

Puertos definidos en el núcleo de aplicación:

```java
public interface CreateOrderUseCase {
    OrderResult execute(CreateOrderCommand command);
}

public interface OrderRepository {
    void save(Order order);
    Optional<Order> findById(UUID orderId);
}

public interface OutboxPort {
    void append(IntegrationMessage message);
}
```

Caso de uso simplificado, sin dependencias de Spring:

```java
public final class CreateOrderHandler implements CreateOrderUseCase {
    private final OrderRepository orders;
    private final OutboxPort outbox;

    public CreateOrderHandler(OrderRepository orders, OutboxPort outbox) {
        this.orders = orders;
        this.outbox = outbox;
    }

    @Override
    public OrderResult execute(CreateOrderCommand command) {
        Order order = Order.create(command);
        orders.save(order);
        outbox.append(IntegrationMessage.orderCreated(order));
        outbox.append(IntegrationMessage.reserveInventory(order));
        return OrderResult.from(order);
    }
}
```

Configuraría el límite transaccional mediante un decorador Spring administrado como bean:

```java
public final class TransactionalCreateOrder implements CreateOrderUseCase {
    private final CreateOrderUseCase delegate;
    private final TransactionTemplate transaction;

    public TransactionalCreateOrder(CreateOrderUseCase delegate,
                                    TransactionTemplate transaction) {
        this.delegate = delegate;
        this.transaction = transaction;
    }

    @Override
    public OrderResult execute(CreateOrderCommand command) {
        return transaction.execute(status -> delegate.execute(command));
    }
}
```

El adaptador REST invoca el decorador y transforma el resultado en una respuesta HTTP. Las implementaciones JPA de los puertos de persistencia y Outbox utilizan el mismo datasource y transaction manager. El control de idempotencia de la solicitud también debe ejecutarse dentro de esa transacción; se omite del fragmento para concentrarse en la separación arquitectónica.

El publicador Outbox constituye otro caso de uso: recupera mensajes persistidos y los envía a Pub/Sub fuera de la transacción que creó la orden. No debe confundirse el puerto de registro Outbox con un publicador remoto directo.

## Ventajas y controles

- Pruebas unitarias del dominio sin arrancar Spring ni PostgreSQL.
- Pruebas de casos de uso con puertos sustituidos y pruebas de adaptadores contra infraestructura real mediante Testcontainers.
- Separación entre entidades JPA, DTO REST y objetos del dominio cuando sus modelos evolucionan de forma distinta.
- Adaptador de pagos reemplazable sin modificar las invariantes del negocio.

El objetivo es reducir el acoplamiento, no introducir interfaces para cada clase. Los puertos se justifican en límites de aplicación e infraestructura; el dominio puede utilizar clases concretas donde no exista una necesidad de sustitución.
