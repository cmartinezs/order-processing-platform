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
