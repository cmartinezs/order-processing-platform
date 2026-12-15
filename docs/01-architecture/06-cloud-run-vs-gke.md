# 1.6. ¿Cuándo elegirías Cloud Run frente a GKE para esta solución?

[Volver a la actividad](README.md)

## Decisión inicial: Cloud Run

La plataforma tiene servicios HTTP, consumidores de eventos y procesos de background acotados. No se conocen requerimientos de infraestructura que obliguen a utilizar Kubernetes. Por ello elegiría Cloud Run como primera plataforma de despliegue.

| Criterio | Cloud Run | GKE |
| --- | --- | --- |
| Operación | Menor administración de infraestructura; foco en aplicaciones. | Requiere gestionar cargas Kubernetes, políticas y configuración del clúster (incluso con Autopilot). |
| Escalado | Servicios HTTP según demanda; límites de instancias y concurrencia. | HPA y otros mecanismos según CPU, métricas y configuración. |
| Pub/Sub | Integración natural con suscripciones push HTTP. | Flexibilidad para consumidores pull o push y procesamiento residente. |
| Background | Configuración explícita de CPU, instancias mínimas o trabajos/worker pools. | Deployments y Jobs adecuados para procesos residentes o por lotes. |
| Red y scheduling | Capacidades administradas y menor control del entorno. | Mayor control de políticas de red, scheduling y topología de cargas. |
| Costos | Atractivo para demanda variable; las instancias permanentes también tienen costo. | Puede ser conveniente para carga sostenida y utilización compartida; requiere comparar costo total. |

## Configuración de partida

- Order API: servicio HTTP con concurrencia y máximo de instancias acotados; instancias mínimas según SLO y medición de cold starts.
- Consumidores de Pub/Sub: endpoints internos autenticados, con concurrencia ajustada al trabajo y a los límites de PostgreSQL.
- Publicadores Outbox y ejecutores de pagos: ejecución con CPU disponible fuera de solicitudes y al menos una instancia activa, reclamación durable de trabajo y recuperación de leases.
- Reconciliación: tareas periódicas mediante Cloud Scheduler y endpoints autenticados o Cloud Run Jobs.

Un `@Scheduled` en una instancia con facturación por solicitud y mínimo cero no es una estrategia confiable de ejecución continua. Tampoco debe suponerse que una instancia mínima sea inmortal: las instancias pueden reiniciarse, por lo que el estado de procesamiento debe ser durable.

## Cuándo evaluaría GKE

Reconsideraría la decisión si las pruebas demuestran necesidades de consumidores pull intensivos, escalado personalizado que Cloud Run no cubra adecuadamente, scheduling especializado, políticas avanzadas de red, cargas residentes de alto volumen o una mejora demostrable del costo total en operación sostenida. Evaluaría primero las opciones administradas de Cloud Run, incluidos worker pools, antes de añadir la complejidad de un clúster.

La comparación se realizaría con un benchmark representativo que mida throughput, latencias p95/p99, tiempo de recuperación, antigüedad del backlog, consumo de conexiones, recursos y costo mensual. También consideraría el esfuerzo humano de operación, actualizaciones y seguridad.

No establecería un umbral de transacciones por segundo arbitrario para migrar a GKE: dependerá de la naturaleza de las cargas y los SLO acordados.

## Referencias

- [Cloud Run: opciones de despliegue](https://docs.cloud.google.com/run/docs/overview/what-is-cloud-run)
- [Cloud Run: instancias mínimas](https://docs.cloud.google.com/run/docs/configuring/min-instances)
- [Cloud Run: recomendaciones de desarrollo](https://docs.cloud.google.com/run/docs/tips/general)
