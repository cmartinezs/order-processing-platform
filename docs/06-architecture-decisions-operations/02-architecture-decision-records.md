# 6.2. Architecture Decision Records (ADRs)

[Volver a la actividad](README.md)

Registraría las decisiones que tienen un impacto significativo en atributos de calidad, costos, seguridad o evolución. Un ADR documenta el contexto y las restricciones que existían al decidir, las alternativas consideradas, la decisión, sus consecuencias y las condiciones bajo las cuales debería reconsiderarse.

Los siguientes ADRs se consideran **propuestos** para esta evaluación. Su aceptación formal requeriría revisión del equipo responsable y evidencia de validación técnica; no representan decisiones ya aprobadas por una compañía.

| ADR | Decisión | Motivación principal |
| --- | --- | --- |
| [ADR-001](adr/ADR-001-cloud-run.md) | Cloud Run antes que GKE | Reducir complejidad operacional sin perder capacidad de evolución |
| [ADR-002](adr/ADR-002-distributed-consistency.md) | Saga orquestada, Outbox e Inbox | Resolver fallos parciales y evitar duplicación de efectos comerciales |
| [ADR-003](adr/ADR-003-persistence-concurrency.md) | PostgreSQL por contexto y Spring MVC con Virtual Threads | Consistencia local, sencillez y control de recursos |
| [ADR-004](adr/ADR-004-workload-identity.md) | Identidades administradas y federación sin claves JSON | Reducir exposición de credenciales y aplicar mínimo privilegio |

## Ciclo de vida

```mermaid
flowchart LR
    P[Propuesto] --> R[Revisión técnica]
    R -->|Evidencia suficiente| A[Aceptado]
    R -->|Alternativa descartada| X[Rechazado]
    R -->|Falta información| P
    A -->|Nueva decisión| S[Sustituido por otro ADR]
```

Mantendría los ADRs en Git. Las decisiones aceptadas no se reescriben para ocultar el contexto original: una decisión que cambia genera un ADR que sustituye al anterior. Los ajustes editoriales se permiten sin alterar su significado histórico.

Para cada decisión exigiría al menos un criterio verificable de validación: prueba de carga, prueba de fallo, análisis de permisos o evidencia operacional. La revisión de arquitectura se concentrará en decisiones significativas y no en exigir ADRs para cada modificación menor.
