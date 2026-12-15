# 06. Decisiones arquitectónicas y gestión de producción

[Volver al índice principal](../../README.md)

## Resumen

Como responsable técnico, mantendría la arquitectura, los contratos, las decisiones y los procedimientos operacionales bajo control de versiones. El objetivo no es solamente desplegar microservicios, sino poder evolucionarlos, diagnosticar fallos y recuperar el procesamiento sin comprometer inventario ni pagos.

La estrategia combina documentación como código, decisiones registradas mediante ADRs, despliegues incrementales, gestión de incidentes basada en SLO y un registro de riesgos priorizado. Se mantienen las decisiones de las actividades anteriores: Cloud Run, PostgreSQL por contexto lógico, Saga orquestada, Outbox/Inbox y reconciliación financiera.

Los procedimientos, umbrales y roles son propuestas de diseño, sujetos a validación con el equipo y en ambientes de prueba. No se presupone que los recursos de GCP ya estén aprovisionados.

## Índice

1. [Diagramas C4 y UML necesarios](01-c4-uml-diagrams.md)
2. [Architecture Decision Records (ADRs)](02-architecture-decision-records.md)
3. [Estrategia de despliegue y rollback](03-deployment-rollback.md)
4. [Gestión de incidentes y diagnóstico en producción](04-incident-management.md)
5. [Identificación de riesgos técnicos y acciones para reducir deuda técnica](05-risks-technical-debt.md)

## Resultado esperado

Una arquitectura comprensible para desarrollo, operaciones y seguridad; cambios trazables; capacidad de recuperar servicios sin perder el estado durable del negocio; y criterios explícitos para priorizar mejoras según impacto y evidencia.

## Gobierno técnico y operación productiva

### Vistas de arquitectura y decisiones

```mermaid
flowchart LR
    C[Cliente / sistema consumidor] -->|Crear y consultar órdenes| O[Order Processing Platform]
    C -->|Autenticación| I[Proveedor de identidad OIDC]
    O -->|Validación JWT y JWKS| I
    O -->|Cobros, consultas y reembolsos| P[Proveedor de pagos]
    O -->|Envío de mensajes| N[Proveedor de notificaciones]
    S[Equipo de soporte autorizado] -->|Diagnóstico y recuperación auditada| O
```

Se mantienen C4 de contexto y contenedores para límites y dependencias, C4 de componentes para puertos y adaptadores, UML de clases para el modelo de dominio, secuencias para flujos distribuidos, estados para la Saga y ER para persistencia. Los diagramas viven junto a los contratos y decisiones bajo control de versiones.

| ADR | Decisión propuesta | Alternativas consideradas |
| --- | --- | --- |
| [ADR-001](adr/ADR-001-cloud-run.md) | Cloud Run inicialmente | GKE y otras formas de ejecución administrada |
| [ADR-002](adr/ADR-002-distributed-consistency.md) | Saga orquestada con Outbox e Inbox | Coreografía y coordinación síncrona/distribuida |
| [ADR-003](adr/ADR-003-persistence-concurrency.md) | PostgreSQL, JPA y Virtual Threads | Modelo reactivo y pools tradicionales |
| [ADR-004](adr/ADR-004-workload-identity.md) | Identidades administradas y federación | Claves persistentes y credenciales de larga duración |

Los ADRs explican contexto, alternativas, consecuencias y condiciones de revisión. Su estado es propuesto; deben validarse con el equipo y las pruebas correspondientes.

### Despliegue y rollback

```mermaid
flowchart TD
    A[Digest validado en staging] --> B[Expandir esquema compatible]
    B --> C[Desplegar revisión candidata sin tráfico]
    C --> D[Smoke tests y permisos]
    D -->|Correcto| E[Canary 5%]
    D -->|Falla| R[Abortar candidato]
    E --> F{Métricas y efectos correctos}
    F -->|Sí| G[25% - 50% - 100%]
    F -->|No| H[Rollback a revisión estable]
    G --> I[Verificar backlog y reconciliación]
    I --> J[Contract posterior]
    H --> I
```

Una revisión anterior de Cloud Run puede recuperar la aplicación HTTP, pero no revertir cobros, reservas ni mensajes publicados. Los workers residentes deben detenerse o coordinarse explícitamente mediante mecanismos de exclusión y recuperación durable. Las migraciones siguen expand/contract; una restauración de base de datos exige reconciliación con el broker y los proveedores antes de habilitar nuevamente escrituras.

### Gestión de incidentes

```mermaid
flowchart TD
    A[Alerta o reporte] --> B[Clasificar impacto y severidad]
    B --> C[Identificar servicio, revisión y dependencia]
    C --> D[Contener y preservar evidencia]
    D --> E[Mitigar o recuperar servicio]
    E --> F[Reconciliar órdenes, stock y pagos]
    F --> G{Invariantes y SLO recuperados}
    G -->|No| C
    G -->|Sí| H[Cierre y postmortem]
```

La investigación comienza con el síntoma del cliente y continúa por SLO, revisión desplegada, logs, trazas, estado de Saga, Outbox, Inbox y operación externa. Se designan responsables de coordinación, mitigación y comunicación. El replay se autoriza después de corregir la causa y preservar la identidad del mensaje. Se registra cronología, impacto, mitigación y acciones posteriores en un postmortem sin culpabilización.

### Riesgos prioritarios y plan de acción

| Riesgo | Control principal |
| --- | --- |
| Pérdida de publicación o efectos duplicados | Outbox, Inbox, identidades comerciales e invariantes SQL |
| Cobro incierto o compensación incompleta | Reconciliación, deadlines y revisión manual |
| Saturación y fallos en cascada | Backpressure, presupuestos de conexiones y resiliencia |
| Exposición de credenciales | ADC, WIF, mínimo privilegio y revocación |
| Migración o rollback inconsistente | Un único escritor, compatibilidad y recuperación ensayada |
| Fallo compartido de Cloud SQL | HA regional, backups/PITR y validación de recuperación |

El [registro detallado](05-risks-technical-debt.md) identifica 12 riesgos y 8 acciones priorizadas. Antes de producción se requiere validar idempotencia, compensaciones, eliminación de claves y recuperación. Antes de escalar tráfico se deben validar SLO, carga, contratos y runbooks. La separación física de bases, sustitución del polling Outbox y adopción de un motor de Saga se reconsideran cuando exista evidencia que justifique el costo y la complejidad.
