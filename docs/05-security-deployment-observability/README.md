# 05. Seguridad, despliegue y observabilidad en GCP

[Volver al índice principal](../../README.md)

## Resumen

La operación se basa en Cloud Run, Cloud SQL privado, Pub/Sub autenticado e identidades administradas por despliegue. Se elimina el uso de claves JSON persistentes, se aplica mínimo privilegio y se establece una cadena de entrega reproducible por digest, con pruebas y promoción controlada. La observabilidad relaciona solicitudes HTTP, eventos, estados de Saga y operaciones externas mediante logs estructurados, métricas y trazas.

## Supuestos y decisiones

- Se mantiene la arquitectura de [actividad 1](../01-architecture/README.md), con balanceador HTTPS externo, Order API y workers internos separados.
- Cloud Build es la opción nativa inicial; GitHub Actions con WIF es una alternativa equivalente, ilustrada en esta actividad. No se requieren ambos pipelines.
- Los ejemplos de configuración son propuestas; no se ha aprovisionado infraestructura ni ejecutado despliegues.
- Los umbrales, región, capacidad y objetivos de servicio deben validarse con carga y requisitos comerciales reales.

## Índice

1. [Estrategia de autenticación y autorización mediante IAM](01-iam-authentication-authorization.md)
2. [Uso de cuentas de servicio e identidades federadas](02-service-accounts-federation.md)
3. [Eliminación de claves JSON almacenadas en los servicios](03-json-key-elimination.md)
4. [Integración de Secret Manager con Spring Boot](04-secret-manager.md)
5. [Configuración de conectividad hacia Cloud SQL y servicios privados](05-private-connectivity.md)
6. [Estrategia de contenedores Docker multi-stage](06-docker-multi-stage.md)
7. [Pipeline CI/CD mediante Cloud Build o GitHub Actions con WIF](07-cicd-wif.md)
8. [Uso de Artifact Registry](08-artifact-registry.md)
9. [Logging estructurado, métricas, trazas distribuidas y alertas mediante Cloud Logging y Cloud Monitoring](09-observability.md)
10. [Definición de indicadores de disponibilidad y latencia (SLO)](10-slos.md)

## Modelo de seguridad y operación

### Identidades y conectividad

```mermaid
flowchart LR
    C[Cliente] -->|Access token OAuth2| LB[HTTPS Load Balancer]
    LB --> A[Order API: Spring Security]
    P[Pub/Sub] -->|ID token de cuenta push| W[Worker: Cloud Run IAM]
    S[Cloud Scheduler] -->|ID token propio| W
    A -->|ADC: identidad runtime| DB[Cloud SQL]
    W -->|ADC: identidad runtime| DB
    W -->|ADC: IAM Publisher| P
    A -->|Clave HMAC propia| SM[Secret Manager]
    W -->|Secretos por servicio| SM
```

OAuth2 protege la API y su autorización de negocio; IAM protege los recursos y las invocaciones entre workloads. Cada despliegue dispone de su propia cuenta de servicio con mínimo privilegio. Las credenciales de runtime se obtienen mediante ADC; GitHub Actions utiliza WIF si se adopta esa alternativa a Cloud Build. No se almacenan claves JSON de cuentas de servicio en imágenes ni entornos.

```mermaid
flowchart TB
    Internet[Internet] --> LB[External HTTPS Load Balancer]
    LB --> API[Order API: restricted ingress]
    BUS[Pub/Sub push autenticado] --> WORK[Workers internos]
    subgraph VPC[Red VPC]
        SUB[Subred para Direct VPC egress]
        SQL[Cloud SQL PostgreSQL HA: IP privada]
        SUB --> SQL
    end
    API --> SUB
    WORK --> SUB
    WORK -->|HTTPS egress controlado| EXT[Proveedor externo]
```

Cloud SQL permanece en red privada, con conectividad VPC y Java Connector con autenticación IAM. Secret Manager conserva únicamente los secretos de aplicación que no pueden reemplazarse por identidad administrada, como credenciales del proveedor externo y la clave HMAC de idempotencia de Order API, con acceso limitado a su identidad y rotación compatible con registros vigentes. Payment Worker permanece privado: consulta al proveedor mediante polling; los webhooks se consideran una extensión opcional con adaptador aislado. La remediación incluye detectar claves existentes, migrar a identidad administrada, verificar acceso, revocar y auditar las claves antiguas.

### Cadena de entrega

```mermaid
flowchart LR
    PR[Pull request] --> T[Unitarias, integración y contratos]
    T --> Q[Quality gates y revisión]
    Q --> M[Merge protegido]
    M --> B[Build de imagen]
    B --> S[SBOM y escaneo]
    S --> R[Artifact Registry: digest]
    R --> ST[Staging + smoke tests]
    ST --> AP[Aprobación producción]
    AP --> MIG[Migración compatible]
    MIG --> C[Revisión canary]
    C --> V{SLO y validación}
    V -->|OK| P[Promover tráfico]
    V -->|Fallo| RB[Rollback de tráfico]
```

El pipeline verifica pruebas y contratos, construye una imagen Docker multi-stage Java 21 con usuario no privilegiado, escanea vulnerabilidades y publica en Artifact Registry. El mismo digest se promueve entre ambientes. Las migraciones Flyway se ejecutan como un paso controlado y compatible, no simultáneamente al arrancar cada réplica. La producción utiliza aprobación, despliegue gradual y validación de métricas.

### Observabilidad y objetivos iniciales

```mermaid
flowchart LR
    A[HTTP POST] --> B[Transacción Order + Outbox]
    B --> C[Publicación Pub/Sub]
    C --> D[Inventory Consumer]
    D --> E[Payment Worker]
    E --> F[Proveedor externo]
    F --> G[Compromiso inventario]
    G --> H[Order Confirmed]
    A -.-> O[Cloud Trace / Logging]
    D -.-> O
    E -.-> O
    G -.-> O
```

| SLI | Objetivo inicial (30 días) |
| --- | --- |
| Disponibilidad REST | 99,9% de solicitudes elegibles correctas |
| Latencia de creación | p95 ≤ 500 ms hasta aceptación durable |
| Latencia de consulta | p95 ≤ 300 ms |
| Finalización comercial | 99% de órdenes con resultado terminal válido en ≤ 60 s |
| Publicación Outbox | 99,9% en ≤ 10 s |
| Integridad comercial | Cero cobros/reservas duplicados y cero stock negativo |

Los objetivos son hipótesis de diseño. Se contabilizan fallos de capacidad y del proveedor externo cuando afectan la experiencia del cliente. Una orden pendiente o en revisión manual no es un resultado terminal válido. La integridad es una invariante sin tolerancia, no un presupuesto de error.

Cloud Logging centraliza registros JSON; Cloud Monitoring combina métricas HTTP, pools, backlog, antigüedad de Outbox, pagos inciertos, compensaciones y DLQ. OpenTelemetry propaga contexto HTTP y eventos hacia Cloud Trace. Los identificadores de órdenes y eventos se reservan para logs y trazas, no para etiquetas de métricas de alta cardinalidad. Las alertas combinan burn rate de SLO y violaciones de integridad, con responsables y runbooks.
