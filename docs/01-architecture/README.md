# 01. Diseño de arquitectura y definición de servicios (12 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Propongo una migración incremental hacia cuatro microservicios delimitados por capacidades de negocio: Order, Inventory, Payment y Notification. El procesamiento de una orden se coordina mediante una Saga orquestada desde Order Service, con transacciones locales, consistencia eventual y comunicación asíncrona mediante Pub/Sub. Los servicios mantienen propiedad exclusiva sobre sus datos y se implementan con arquitectura hexagonal, Java 21 y Spring Boot 3.4+ (una versión soportada y compatible con las dependencias seleccionadas).

La infraestructura inicial será Cloud Run y Cloud SQL para PostgreSQL. Se utilizarán Outbox e Inbox para proteger la publicación y el consumo, y reconciliación para operaciones de pago con resultado incierto. Se prioriza la independencia operacional sin introducir Kubernetes antes de justificarlo.

## Supuestos

- La aceptación de una orden puede separarse de su confirmación comercial; el cliente puede consultar su estado posteriormente.
- Existe una fuente comercial autorizada de productos y precios en el sistema actual. Inicialmente se conserva detrás de un contrato de consulta o proyección local; no se extrae un nuevo servicio de catálogo sin evidencia de necesidad.
- El proveedor de pagos ofrece claves de idempotencia y consulta de transacciones. Si no las ofrece, se restringirán los reintentos de resultado incierto y se requerirá reconciliación asistida.
- La capacidad, latencia, región y presupuesto definitivos se determinarán mediante pruebas y requisitos operacionales. Se asume inicialmente una región con alta disponibilidad zonal para los datos.
- La propuesta describe un diseño objetivo y una estrategia de transición, no una plataforma ya implementada o medida.

## Índice

1. [¿Cómo dividirías las responsabilidades entre los microservicios?](01-service-decomposition.md)
2. [¿Qué bounded contexts identificarías y cómo aplicarías principios de DDD?](02-ddd-bounded-contexts.md)
3. [¿Cómo implementarías arquitectura hexagonal?](03-hexagonal-architecture.md)
4. [¿Qué responsabilidades tendría cada servicio y cómo se comunicarían?](04-service-communication.md)
5. [¿Qué componentes utilizarías de GCP y por qué?](05-gcp-components.md)
6. [¿Cuándo elegirías Cloud Run frente a GKE para esta solución?](06-cloud-run-vs-gke.md)
7. [Diagrama de arquitectura C4 de contexto o contenedores](07-c4-diagram.md)

## Propuesta de arquitectura en síntesis

### Límites del dominio

| Contexto | Responsabilidad | Agregado principal |
| --- | --- | --- |
| Order Management | Aceptación, ciclo de vida y coordinación de la Saga | Order |
| Inventory Management | Disponibilidad, reserva, compromiso y liberación | InventoryItem, Reservation |
| Payment Processing | Cobros, reembolsos y reconciliación | Payment |
| Notification | Entrega y seguimiento de comunicaciones | Notification |

Order API y Order Worker son unidades de despliegue del mismo contexto; comparten sus datos sin introducir un nuevo bounded context. Los demás servicios poseen sus propias bases lógicas. Payment incorpora una capa anticorrupción frente al proveedor externo. Una falla de notificación no revierte una orden confirmada.

### Vista C4 de contenedores

La siguiente vista sintetiza las relaciones principales; el capítulo [C4](07-c4-diagram.md) incluye también la infraestructura transversal.

```mermaid
flowchart TB
    USER["Cliente / Aplicación<br/>[Persona / Sistema externo]"]
    IDP["Proveedor de identidad<br/>[Sistema externo, OIDC]"]
    PAY["Proveedor de pagos<br/>[Sistema externo]"]
    MSG["Proveedor de notificaciones<br/>[Sistema externo]"]
    USER -->|Autenticación OIDC| IDP
    subgraph SYSTEM["Order Processing Platform — GCP"]
        LB["Application Load Balancer<br/>[Contenedor de ingreso, HTTPS]"]
        OA["Order API<br/>[Contenedor, Spring Boot / Cloud Run]<br/>Creación y consulta"]
        OW["Order Worker<br/>[Contenedor, Spring Boot / Cloud Run]<br/>Saga, Inbox y Outbox"]
        BUS["Cloud Pub/Sub<br/>[Contenedor de mensajería]<br/>Topics, suscripciones y DLQ"]
        INV["Inventory Service<br/>[Contenedor, Spring Boot / Cloud Run]<br/>Reservas y existencias"]
        PMT["Payment Service<br/>[Contenedor, Spring Boot / Cloud Run]<br/>Cobros y reconciliación"]
        NOT["Notification Service<br/>[Contenedor, Spring Boot / Cloud Run]<br/>Entregas y reintentos"]
        subgraph SQL["Cloud SQL PostgreSQL — bases lógicas privadas"]
            ODB[(Orders DB)]
            IDB[(Inventory DB)]
            PDB[(Payments DB)]
            NDB[(Notifications DB)]
        end
        LB -->|REST HTTPS| OA
        OA -->|JPA / JDBC| ODB
        OW -->|JPA / JDBC| ODB
        OW -->|Publica comandos y eventos| BUS
        BUS -->|Push HTTPS autenticado| OW
        BUS -->|Push HTTPS autenticado| INV
        INV -->|Publica resultados| BUS
        BUS -->|Push HTTPS autenticado| PMT
        PMT -->|Publica resultados| BUS
        BUS -->|Eventos de órdenes| NOT
        INV -->|JPA / JDBC| IDB
        PMT -->|JPA / JDBC| PDB
        NOT -->|JPA / JDBC| NDB
    end
    USER -->|REST HTTPS + access token| LB
    OA -.->|JWKS y validación JWT| IDP
    PMT -->|HTTPS / operación idempotente| PAY
    NOT -->|HTTPS / envío| MSG
```

### Puertos y adaptadores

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

El dominio mantiene sus invariantes sin depender de Spring ni de infraestructura. Los casos de uso coordinan las transacciones mediante puertos; REST, Pub/Sub y JPA son adaptadores reemplazables. La comunicación síncrona se reserva para solicitudes que requieren respuesta inmediata y para integraciones externas; la coordinación entre contextos utiliza comandos y eventos.

### Decisiones de infraestructura

| Componente | Justificación |
| --- | --- |
| Application Load Balancer | Entrada HTTPS y enrutamiento progresivo durante la migración |
| Cloud Run | Escalado independiente con menor carga operacional |
| Cloud SQL | PostgreSQL administrado, HA regional y propiedad lógica por contexto |
| Pub/Sub | Desacoplamiento, suscripciones independientes, reentregas y DLQ |
| IAM, Secret Manager | Identidades administradas y secretos protegidos |
| Cloud Build, Artifact Registry | Entrega reproducible de imágenes |
| Cloud Logging, Monitoring, Trace | Diagnóstico y seguimiento de objetivos de servicio |
| Cloud Scheduler | Reconciliación y recuperación periódica |

Cloud Run es la opción inicial. Los procesos residentes requieren CPU disponible fuera de solicitudes e instancias activas; no dependen de un temporizador en un servicio escalado a cero. GKE se evaluaría si las necesidades de scheduling, consumidores pull, red, carga sostenida o costo total lo justifican.

### Transición desde el monolito

```mermaid
flowchart LR
    A[Medir y delimitar monolito] --> B[Extraer notificaciones]
    B --> C[Extraer inventario y pagos]
    C --> D[Activar Saga de órdenes]
    D --> E[Retirar rutas legacy]
```

La extracción sigue Strangler Fig, con contratos compatibles, validación por incremento y un único escritor autorizado por contexto durante cada corte. La propuesta evita incorporar Kubernetes u otros componentes sin evidencia de necesidad.
