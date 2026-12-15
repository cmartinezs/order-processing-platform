# 6.1. Diagramas C4 y UML necesarios

[Volver a la actividad](README.md)

Utilizaría C4 para comunicar la estructura del sistema a distintos niveles de abstracción y UML para representar comportamiento y restricciones del dominio. No duplicaría diagramas que ya tienen una representación válida en las otras actividades; mantendría una fuente por vista y referencias a ella.

## Vistas arquitectónicas

| Vista | Audiencia y propósito | Artefacto |
| --- | --- | --- |
| C4 Contexto (L1) | Negocio, seguridad y equipos externos: límites del sistema y actores | Diagrama siguiente |
| C4 Contenedores (L2) | Desarrollo y operaciones: servicios, datos y comunicación | [Actividad 1.7](../01-architecture/07-c4-diagram.md) |
| C4 Componentes (L3) | Desarrollo: responsabilidades internas de Order Worker | Diagrama de componentes siguiente |
| UML Secuencia | Desarrollo y QA: escenarios exitosos y compensaciones | [Actividad 3.9](../03-distributed-consistency/09-order-processing-flow.md) |
| UML Estados | Negocio y QA: transiciones válidas y terminales | [Actividad 3.8](../03-distributed-consistency/08-order-states-traceability.md) |
| Modelo entidad-relación | Desarrollo y DBA: persistencia y restricciones | [Actividad 4.1](../04-persistence-concurrency-testing/01-jpa-postgresql.md) |
| Despliegue | Operaciones: topología, identidades y dependencias | [Actividad 1.7](../01-architecture/07-c4-diagram.md) y [Actividad 5.5](../05-security-deployment-observability/05-private-connectivity.md) |

## C4 — Contexto del sistema

```mermaid
flowchart LR
    C[Cliente / sistema consumidor] -->|Crear y consultar órdenes| O[Order Processing Platform]
    C -->|Autenticación| I[Proveedor de identidad OIDC]
    O -->|Validación JWT y JWKS| I
    O -->|Cobros, consultas y reembolsos| P[Proveedor de pagos]
    O -->|Envío de mensajes| N[Proveedor de notificaciones]
    S[Equipo de soporte autorizado] -->|Diagnóstico y recuperación auditada| O
```

La plataforma es el sistema bajo análisis. Pub/Sub y Cloud SQL son elementos internos que aparecen en la vista de contenedores, no sistemas de negocio externos. El equipo de soporte opera mediante herramientas y accesos restringidos, no mediante modificación directa de estados.

## C4 — Componentes de Order Worker

```mermaid
flowchart TB
    B[Pub/Sub] -->|Push autenticado| A[Adaptador de entrada]
    subgraph OW[Order Worker - Spring Boot]
      A --> U[ProcessOrderEventUseCase]
      U --> S[Saga Coordinator]
      S --> D[Order Aggregate]
      U --> P[Puerto transaccional de persistencia]
      P --> J[Adaptador JPA y SQL]
      T[Outbox Relay] --> R[Repositorio Outbox]
      Q[Recuperación periódica] --> S
      R --> J
      T --> E[Adaptador Pub/Sub Publisher]
    end
    J --> DB[(Orders DB: orders, saga, inbox, outbox, history)]
    E -->|Publicación confirmada| B
```

El adaptador entrante invoca un caso de uso transaccional que valida Inbox, ejecuta la transición y persiste estado, historial y Outbox. El publicador procesa el Outbox por separado; no realiza la publicación como parte de la transacción de dominio. El coordinador tampoco realiza el cobro directamente: genera comandos para Payment Service.

## UML — Modelo de dominio simplificado

```mermaid
classDiagram
    class Order {
        +UUID id
        +OrderStatus status
        +long version
        +inventoryReserved(event)
        +paymentSucceeded(event)
        +inventoryCommitted(event)
    }
    class OrderItem {
        +String sku
        +int quantity
        +Money unitPrice
    }
    class Money {
        +long amount
        +String currency
    }
    class SagaExecution {
        +UUID orderId
        +String expectedOperationId
        +Instant deadline
        +String currentStep
    }
    class OrderStatusHistory {
        +long orderVersion
        +String reasonCode
        +Instant occurredAt
    }
    Order "1" *-- "1..*" OrderItem
    OrderItem --> Money
    Order "1" -- "1" SagaExecution
    Order "1" -- "1..*" OrderStatusHistory
```

La relación es conceptual dentro del contexto Order. No representa relaciones JPA obligatorias, ni referencias a entidades persistidas en otros contextos. Money se representa en unidades menores de moneda. Las reglas de estado impiden confirmar una orden sin evidencia de pago exitoso y stock comprometido.

## Mantenimiento

Versionaría los diagramas Mermaid junto con el código y los contratos. Una modificación de límites, estados, comunicaciones o despliegue debe actualizar la vista afectada en el mismo pull request. Reservaría el nivel C4 de código para componentes particularmente complejos y evitaría mantener diagramas de clases generados manualmente para cada entidad trivial.

En revisión verificaría nombres y responsabilidades consistentes, flechas con semántica definida, ausencia de acceso cruzado a bases de datos y trazabilidad entre diagramas, OpenAPI, AsyncAPI y ADRs.
