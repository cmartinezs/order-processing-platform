# 1.7. Diagrama de arquitectura C4 de contenedores

[Volver a la actividad](README.md)

## Nivel 2 — Contenedores

La siguiente representación estructurada utiliza Mermaid y las convenciones del modelo C4: personas, sistemas externos, contenedores ejecutables, almacenes de datos, límites de sistema y relaciones identificadas con su propósito y tecnología. Se utiliza `flowchart` para favorecer la compatibilidad con el renderizador de GitHub.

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

## Lectura del diagrama

- **Order API y Order Worker** son dos unidades de despliegue del mismo microservicio y bounded context. Comparten únicamente la base de órdenes, que es propiedad exclusiva de ese contexto. El API atiende solicitudes públicas; el worker coordina la Saga, recibe eventos y publica el Outbox.
- **Inventory, Payment y Notification** son servicios con datos y reglas independientes. Cada uno puede escalar sin exigir el escalado de los demás.
- **Pub/Sub** desacopla los participantes. Las flechas no representan invocaciones síncronas de negocio entre microservicios.
- **Cloud SQL** representa inicialmente una instancia física regional con bases lógicas independientes, no una base compartida por todos los servicios.
- **Proveedor de pagos** se integra exclusivamente desde Payment Service. Los resultados inciertos se resuelven mediante reconciliación, no mediante reintentos ciegos.

## Infraestructura transversal

El siguiente diagrama complementario separa las dependencias operacionales del flujo de negocio para evitar saturar el C4 principal.

```mermaid
flowchart LR
    SRC[Repositorio Git] --> CI[Cloud Build]
    CI --> REG[Artifact Registry]
    CI -->|Despliegue autorizado| RUN[Cloud Run]
    REG -->|Imagen por digest| RUN
    IAM[IAM y service accounts] -.-> RUN
    RUN -->|Acceso autorizado| SM[Secret Manager]
    RUN -->|Direct VPC egress| SQL[(Cloud SQL privado)]
    RUN -->|Eventos / identidad administrada| PS[Pub/Sub]
    SCH[Cloud Scheduler] -->|Invocación autenticada| RUN
    RUN -->|Logs, métricas y trazas| OBS[Cloud Logging / Monitoring / Trace]
```

Los procesos de publicación y reconciliación forman parte de los servicios que poseen los datos correspondientes. Si se separan físicamente como workers, mantienen los mismos límites de dominio y permisos explícitos.

El diagrama representa la arquitectura objetivo. La transición desde el monolito se realiza mediante la [estrategia de extracción progresiva](01-service-decomposition.md), sin coexistencia de escritores sobre los mismos datos.

La flecha saliente hacia el proveedor incluye la consulta de transacciones para reconciliación periódica. No existe un endpoint público de Payment en v1. Un futuro webhook requerirá una unidad de ingreso separada con verificación de autenticidad y recepción durable, tal como se describe en [Saga y compensaciones](../03-distributed-consistency/06-saga-compensation.md).
