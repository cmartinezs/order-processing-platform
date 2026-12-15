# 6.5. Identificación de riesgos técnicos y acciones para reducir deuda técnica

[Volver a la actividad](README.md)

Mantendría un registro de riesgos vivo, asociado a decisiones, pruebas, métricas y responsables. La probabilidad y el impacto siguientes son estimaciones iniciales cualitativas (alta, media, baja), no resultados medidos. La prioridad se ajustará según evidencia de pruebas y operación.

| ID | Riesgo | Prob. / impacto | Prevención y mitigación | Responsable propuesto |
| --- | --- | --- | --- | --- |
| R01 | Orden aceptada sin publicación efectiva | Alta / alta | Outbox durable, leases, alertas de antigüedad y prueba de caída | Order |
| R02 | Reservas o cobros duplicados | Alta / crítica | Inbox, claves comerciales únicas, idempotencia externa y reconciliación | Inventory / Payment |
| R03 | Pago incierto con reserva vencida | Alta / crítica | Política coordinada de expiración, reconciliación y compensación financiera | Payment / Order |
| R04 | Cascada de latencia y tormenta de reintentos | Alta / alta | Timeouts, bulkheads, circuit breaker, límites de admisión y retry budget | Plataforma / servicios |
| R05 | Agotamiento de conexiones SQL por autoescalado | Media / alta | Presupuesto global de Hikari, límites de instancias y pruebas de carga | Plataforma / DBA |
| R06 | Fallo compartido de Cloud SQL | Media / alta | HA regional, backups/PITR y prueba de recuperación; separar instancias si se justifica | Plataforma / DBA |
| R07 | Incompatibilidad de contrato o eventos tardíos | Media / alta | Cambios aditivos, pruebas de contratos y control de operación esperada | Equipos productores/consumidores |
| R08 | Exposición de credenciales o permisos excesivos | Alta / crítica | ADC, WIF, mínimo privilegio, revocación, escaneo y auditoría | Seguridad / Plataforma |
| R09 | Doble ejecución durante migración desde monolito | Media / crítica | Único escritor por contexto, corte controlado, reconciliación y rollback compatible | Arquitectura / equipos de dominio |
| R10 | Backlog de DLQ o ausencia de trazabilidad | Media / alta | Alertas, propietario por suscripción, runbook, historial durable | Operaciones |
| R11 | Costos de workers permanentes, logs y mensajería | Media / media | Budgets, cuotas, retención y benchmark costo/throughput | Plataforma |
| R12 | Rollback deja operaciones externas ya ejecutadas | Media / crítica | Compatibilidad, fencing, reconciliación y prueba de recuperación de workers | Release manager / Payment |

## Acciones priorizadas

| Prioridad | Acción | Criterio de aceptación |
| --- | --- | --- |
| P0, antes de producción | Implementar y probar idempotencia de negocio, Outbox e Inbox | Caídas y redelivery no producen efectos duplicados; stock no negativo |
| P0 | Eliminar claves JSON y separar identidades | Pruebas de IAM positivas/negativas y ausencia de claves persistentes en runtime |
| P0 | Validar compensaciones y reconciliación | Pago incierto y fallo de stock terminan en estado seguro o revisión trazable |
| P0 | Probar despliegue y recuperación de datos | Rollback y restauración simulados; efectos externos reconciliados |
| P1, antes de escalar tráfico | Ejecutar pruebas de carga y resiliencia | SLO de actividad 5 y presupuesto SQL verificados bajo carga representativa |
| P1 | Incorporar contract testing y validación de diagramas/contratos | CI detecta cambios incompatibles antes del despliegue |
| P1 | Completar dashboards, alertas y runbooks | Guardia puede identificar origen de fallo y recuperar un caso de prueba |
| P2, según evidencia | Optimizar relays, retención, índices y costos; evaluar separación física SQL | Mejora medida de costo, latencia o aislamiento, sin romper contratos |

## Gestión de deuda técnica

Distinguiría deuda aceptada conscientemente de defectos que violan invariantes. No aceptaría como deuda ordinaria una vulnerabilidad crítica, cobros duplicados o pérdida de datos: son bloqueantes de liberación.

Cada elemento de deuda registrará origen, motivación, riesgo, costo estimado, responsable, fecha de revisión y condición de pago. Ejemplos iniciales:

- **Instancia Cloud SQL compartida:** simplifica el inicio, pero introduce un dominio de fallo común. Revisar ante contención sostenida o requisitos de aislamiento.
- **Polling Outbox:** menor complejidad que CDC al comienzo; evaluar alternativas cuando las métricas demuestren que el costo de polling o la latencia incumplen objetivos.
- **Saga propia:** suficiente para el flujo inicial; reconsiderar un motor durable cuando aumenten flujos, temporizadores y complejidad de recuperación.
- **Configuración inicial de pools, resiliencia y SLO:** hipótesis de diseño. Ajustar con resultados reales de carga y fallos, no convertir los valores de ejemplo en defaults permanentes.

Reservaría capacidad periódica para deuda de alto impacto, sin imponer un porcentaje universal. Si el error budget se consume, priorizaría estabilidad y controles correctivos antes que funcionalidades nuevas.

## Plan de evolución y gobierno

La modernización seguirá el enfoque incremental de [1.1](../01-architecture/01-service-decomposition.md). Antes de transferir una capacidad del monolito, exigiría contrato validado, propiedad de datos definida, estrategia de migración, observabilidad y plan de vuelta seguro. Durante el corte existirán mecanismos explícitos para impedir dos escritores sobre el mismo inventario, orden o pago.

La Definition of Done de un cambio de producción incluirá pruebas proporcionales al riesgo, compatibilidad de contratos, migraciones reversibles a nivel de aplicación o plan de corrección, seguridad, evidencia de despliegue, métricas y documentación actualizada. El seguimiento del riesgo se realizará en el backlog del equipo, con revisiones periódicas y después de incidentes significativos.

## Cierre de la propuesta

La confiabilidad de esta plataforma no depende de un patrón aislado ni de una garantía del broker. Se obtiene combinando límites de dominio, transacciones locales, identidades estables de operación, recuperación durable, control de recursos, seguridad y verificación operacional. La arquitectura propuesta puede evolucionar de forma incremental, y su aceptación productiva queda condicionada a la ejecución de las pruebas, validación de SLO y simulacros de recuperación descritos en las actividades anteriores.
