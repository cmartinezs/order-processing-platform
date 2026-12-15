# 5.8. Uso de Artifact Registry

[Volver a la actividad](README.md)

Artifact Registry será el registro privado de imágenes OCI de los microservicios. Elegiría un repositorio Docker regional próximo a Cloud Run y separaría producción y no producción mediante proyectos o repositorios con políticas IAM diferenciadas.

```text
REGION-docker.pkg.dev/PROJECT/order-platform/order-api:COMMIT_SHA
REGION-docker.pkg.dev/PROJECT/order-platform/order-worker:COMMIT_SHA
REGION-docker.pkg.dev/PROJECT/order-platform/inventory-worker:COMMIT_SHA
REGION-docker.pkg.dev/PROJECT/order-platform/payment-worker:COMMIT_SHA
REGION-docker.pkg.dev/PROJECT/order-platform/notification-worker:COMMIT_SHA
```

Los tags servirán para localizar versiones, pero desplegaría por digest `sha256` para evitar cambios inesperados de contenido. Activaría tags inmutables donde corresponda. Si los ambientes están en proyectos distintos, copiaría la imagen preservando su contenido y comprobaría el digest destino antes de promocionarla.

| Actor | Acceso |
| --- | --- |
| Build | Writer limitado al repositorio de construcción |
| Promoción | Reader origen y Writer destino según separación de ambientes |
| Deployer | Reader y permisos de despliegue acotados |
| Cloud Run service agent | Reader donde sea necesario, especialmente para imágenes en otro proyecto |
| Runtime de la aplicación | Sin permisos al registro salvo necesidad explícita |

Habilitaría análisis de vulnerabilidades y una política de aceptación: bloquear vulnerabilidades críticas explotables sin excepción documentada; revisar severidades altas según exposición, disponibilidad de parche y riesgo. Generaría SBOM y evidencia de procedencia, asociadas al commit y digest. Evaluaría Binary Authorization para impedir el despliegue de artefactos no autorizados.

Configurar políticas de limpieza para imágenes no utilizadas y builds antiguos. Proteger los digests de revisiones activas, versiones aprobadas y candidatos de rollback. La limpieza se probará en modo dry-run; si se habilitan tags inmutables considerar sus restricciones sobre borrado. No dependería de `latest` ni reconstruiría una versión anterior para hacer rollback.

Referencia: [Artifact Registry](https://docs.cloud.google.com/artifact-registry/docs/overview), [control de acceso](https://docs.cloud.google.com/artifact-registry/docs/access-control), [cleanup policies](https://docs.cloud.google.com/artifact-registry/docs/repositories/cleanup-policy).
