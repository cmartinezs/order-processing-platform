# 6.3. Estrategia de despliegue y rollback

[Volver a la actividad](README.md)

Utilizaría despliegues incrementales por servicio, imágenes inmutables y revisiones Cloud Run. La unidad de rollback será la revisión de aplicación, no una reversión global e indiscriminada de datos. El flujo extiende el [pipeline de la actividad 5](../05-security-deployment-observability/07-cicd-wif.md).

## Release y promoción

| Etapa | Control de salida |
| --- | --- |
| Pull request | Pruebas unitarias, integración, contratos, revisión y escaneo |
| Build | Imagen identificada por digest, SBOM y provenance |
| Staging | Smoke tests, compatibilidad de mensajes, pruebas de fallo y migraciones |
| Preparación producción | Aprobación, digest validado, backup/PITR verificados y presupuesto de conexiones |
| Canary | Tráfico incremental, métricas por revisión y comprobación de invariantes |
| Promoción | SLO dentro de objetivo y ausencia de degradación comercial |

Para el API comenzaría con una revisión sin tráfico, validada mediante un endpoint etiquetado y autorizado. Luego promovería 5%, 25%, 50% y 100%, con ventanas mínimas y volumen suficiente de solicitudes para que el resultado sea representativo. Los porcentajes son iniciales y pueden adaptarse según carga y criticidad.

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

La promoción se detiene ante violaciones de integridad, errores nuevos de contratos, aumento significativo de errores o latencia, crecimiento sostenido de Outbox/Inbox pendientes, pagos inciertos o consumo acelerado del error budget. Compararía la candidata con la revisión estable y con los objetivos de [5.10](../05-security-deployment-observability/10-slos.md). No promovería una revisión por falta de tráfico suficiente para observar su comportamiento.

## Ejemplo operativo Cloud Run

Comandos ilustrativos para un operador autorizado; los valores se obtienen del expediente del release, no se infieren del nombre de la última revisión.

```bash
# Consultar revisiones y tráfico actual
gcloud run revisions list --service=order-api --region="$REGION" --project="$PROJECT"
gcloud run services describe order-api --region="$REGION" --project="$PROJECT"

# Desplegar el digest previamente validado
gcloud run deploy order-api --image="$IMAGE_REF"   --region="$REGION" --project="$PROJECT" --no-traffic --tag=candidate

# Después de validar la revisión y registrar sus nombres
gcloud run services update-traffic order-api   --region="$REGION" --project="$PROJECT"   --to-revisions="${STABLE_REV}=95,${CANDIDATE_REV}=5"

# Rollback del tráfico HTTP, si se autoriza
gcloud run services update-traffic order-api   --region="$REGION" --project="$PROJECT"   --to-revisions="${STABLE_REV}=100"
```

La revisión estable debe seguir siendo compatible con el esquema y los mensajes actuales; el cambio de tráfico no vuelve a validar automáticamente sus dependencias. Ejecutaría smoke tests y confirmaría métricas después del rollback. Retiraría rutas etiquetadas a candidatas defectuosas conforme al plan de release.

## Particularidades de workers y mensajería

El reparto de tráfico HTTP no controla por sí mismo los procesos de background. Una revisión etiquetada, con instancias mínimas o invocaciones directas, puede continuar reclamando Outbox o intenciones de pago. Por ello, separaría la habilitación de procesamiento de background de la habilitación de tráfico, con un control durable y verificable por versión/worker, inicialmente deshabilitado para candidatas que aún no deben ejecutar efectos reales.

Para consumidores push, usaría una URL estable del servicio y contratos compatibles con ambas revisiones. Para validar una nueva versión en staging utilizaría topics, datos y proveedor de pruebas aislados. No crearía una segunda suscripción de producción para ejecutar el mismo comando contra el proveedor real como mecanismo de shadow testing.

Para un rollback de workers: detener nuevas reclamaciones de la revisión defectuosa, permitir completar operaciones en curso dentro de un límite seguro, verificar leases y operaciones externas inciertas, y habilitar la versión estable. Si no puede confirmarse una ejecución externa, se conserva la identidad de operación y se reconcilia antes de cualquier nuevo efecto. Los workers deben comprobar el control de habilitación al reclamar trabajo y respetar los mecanismos de fencing e idempotencia descritos en la actividad 3.

## Datos y contratos: expand/contract

1. **Expand:** añadir columnas/tablas compatibles, evitando migraciones destructivas y locks prolongados.
2. **Migrate:** desplegar consumidores compatibles, migrar datos por lotes y activar cambios de comportamiento gradualmente.
3. **Contract:** retirar estructuras antiguas solo después de comprobar que no existen revisiones, mensajes pendientes, consumidores o procedimientos de rollback que dependan de ellas.

El rollback de código no deshace migraciones, pagos, reservas ni eventos ya emitidos. Se preferirá una corrección hacia adelante o compensación de negocio cuando no exista compatibilidad hacia atrás.

Ante corrupción de datos, activaría recuperación coordinada: aislar escrituras, conservar evidencia, restaurar backup/PITR a una instancia de recuperación independiente, comparar transacciones y reconciliar efectos externos antes de cambiar el tráfico. No restauraría indiscriminadamente toda la instancia compartida ni reenviaría eventos sin revisar Inbox y el estado del proveedor. Los objetivos RPO y RTO deberán acordarse y probarse mediante simulacros; el SLO HTTP no los define.

## Evidencia del release

Registraría commit, digest, revisión, migraciones, contratos, resultados de pruebas, configuración desplegada, aprobación, porcentajes de tráfico, métricas y resultado final. Así se puede reconstruir el estado de cada release y determinar con precisión qué cambio produjo una regresión.

Referencias: [Cloud Run rollouts y rollback](https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration), [Cloud SQL PITR](https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/pitr).
