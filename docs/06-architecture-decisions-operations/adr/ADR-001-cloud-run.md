# ADR-001 — Cloud Run como plataforma inicial

[Volver al registro de ADRs](../02-architecture-decision-records.md)

**Estado:** Propuesto. **Alcance:** plataforma de ejecución.

## Contexto

Se requieren microservicios Java, APIs HTTP, consumidores Pub/Sub y procesos de publicación/reconciliación. No existen mediciones de carga que justifiquen administración de un clúster Kubernetes. Deben limitarse costos, complejidad operacional y conexiones PostgreSQL.

## Alternativas

| Alternativa | Ventajas | Desventajas |
| --- | --- | --- |
| Cloud Run | Operación administrada, revisiones y escalado independiente | Restricciones de runtime, ejecución residente explícita, cold starts |
| GKE Autopilot | Kubernetes administrado, scheduling y consumidores residentes | Mayor complejidad de workloads, configuración y operación |
| GKE Standard | Control amplio sobre nodos, red y cargas | Mayor responsabilidad operativa y capacidad base que administrar |

## Decisión

Utilizar Cloud Run para APIs y consumidores push autenticados. Los publicadores y ejecutores durables tendrán CPU disponible fuera de solicitudes e instancias activas según el modelo definido en [1.6](../../01-architecture/06-cloud-run-vs-gke.md). Cloud Scheduler ejecutará reconciliaciones periódicas; los jobs atenderán tareas acotadas.

## Consecuencias

Se reduce el trabajo de administración de infraestructura. Se introduce dependencia de las capacidades de Cloud Run y es necesario dimensionar los límites de instancias, CPU, concurrencia y conexiones. Los workers no podrán depender del estado en memoria para recuperar operaciones.

## Validación y reconsideración

Medir p95/p99, backlog, tiempo de recuperación, costo total y conexiones bajo demanda representativa. Reconsiderar GKE cuando existan necesidades demostradas de control o cargas que Cloud Run y sus alternativas administradas no cubran adecuadamente. No fijar un umbral de TPS sin benchmark.
