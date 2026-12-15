# 1.5. ¿Qué componentes utilizarías de GCP y por qué?

[Volver a la actividad](README.md)

Seleccionaría servicios administrados que cubran las capacidades requeridas sin agregar infraestructura innecesaria.

| Componente | Aplicación y justificación |
| --- | --- |
| Cloud Run | Ejecución de microservicios HTTP y consumidores push. Permite controlar concurrencia y escalado por servicio. |
| Application Load Balancer externo + serverless NEG | Entrada HTTPS para Order API; enrutamiento durante la migración desde el monolito. Conserva el Bearer token del cliente para validación por Spring Security. |
| Cloud Armor (opcional) | Protección de la entrada pública y límites de tráfico cuando el perfil de riesgo lo justifique. |
| Cloud SQL para PostgreSQL | Persistencia ACID, backups, recuperación a un punto en el tiempo y alta disponibilidad regional. |
| Pub/Sub | Topics de comandos y eventos, suscripciones independientes, reintentos y dead-letter topics. |
| Secret Manager | Secretos del proveedor de pagos y otros sistemas externos; acceso por identidad y rotación. |
| IAM y cuentas de servicio | Identidad por servicio y autorización granular sobre recursos de GCP; sin archivos JSON de claves privadas. |
| VPC y Direct VPC egress | Conectividad hacia Cloud SQL mediante IP privada. Cloud SQL Java Connector permite establecer conexiones autenticadas y cifradas, utilizando la ruta privada. |
| Artifact Registry | Repositorio privado de imágenes Docker versionadas e identificadas por digest. |
| Cloud Build | Compilación, pruebas y construcción de imágenes; despliegues con una cuenta de servicio específica y permisos acotados. GitHub Actions con WIF es una alternativa. |
| Cloud Logging, Monitoring y Trace | Logs estructurados, métricas, alertas, SLO y trazabilidad distribuida mediante OpenTelemetry. |
| Cloud Scheduler | Activación de trabajos periódicos de reconciliación y verificaciones de operaciones pendientes. |

## Topología operacional

La entrada pública se limita al balanceador y a Order API. Configuraría el ingreso de esa API como `internal-and-cloud-load-balancing`, permitiendo invocaciones sin autenticación IAM en el plano HTTP público, pero exigiendo access tokens válidos y autorización de negocio mediante Spring Security. Los consumidores Pub/Sub se desplegarán separadamente de Order API cuando pertenezcan al mismo contexto de órdenes; no serán rutas públicas expuestas por el balanceador.

Los consumidores internos Cloud Run exigirán autenticación IAM y tendrán como invocadores únicamente las cuentas de servicio correspondientes a sus suscripciones push o procesos autorizados. Cada runtime utiliza su propia identidad administrada para consumir recursos de GCP mediante Application Default Credentials. La identidad del usuario y la identidad de ejecución de un servicio son mecanismos distintos.

Para el acceso a PostgreSQL utilizaría una instancia regional de Cloud SQL con bases lógicas separadas y autenticación por IAM donde corresponda, además de permisos SQL específicos para cada propietario. El tamaño de HikariCP y el máximo de instancias de Cloud Run se determinarán en conjunto, para evitar que el autoescalado agote las conexiones de la base de datos.

## Procesos durables de background

Los publicadores Outbox y los ejecutores de intenciones de pago requieren trabajo aun cuando no exista tráfico HTTP. Inicialmente los desplegaría como procesos de cada contexto con Cloud Run, facturación por instancia y un mínimo de una instancia activa. Pueden compartir el despliegue de su consumidor interno mientras sus perfiles de carga lo permitan; posteriormente pueden separarse sin modificar el dominio.

Usaría reclamación transaccional, leases y reintentos persistidos para tolerar reinicios o solapamiento de instancias. Cloud Scheduler invocará procesos de reconciliación autenticados; no será la única garantía de publicación del Outbox.

## Alternativas y alcance

API Gateway también es una alternativa válida si se necesita gestión de contratos, cuotas o autenticación centralizada. Para esta propuesta elijo un balanceador externo porque Spring Security actuará como Resource Server y el enrutamiento progresivo desde el monolito es importante. Si se adopta API Gateway con backend autenticado, debe resolverse expresamente el tratamiento del encabezado `Authorization`, que puede ser sustituido por la identidad del gateway.

No incorporaría inicialmente GKE, Kafka, Redis ni un service mesh. Estos componentes deben responder a necesidades medidas y no simplemente a una preferencia tecnológica.

## Referencias técnicas

- [Cloud Run: autoscaling](https://docs.cloud.google.com/run/docs/about-instance-autoscaling)
- [Cloud Run: billing settings](https://docs.cloud.google.com/run/docs/configuring/billing-settings)
- [Cloud SQL: conexión desde Cloud Run](https://docs.cloud.google.com/sql/docs/postgres/connect-run)
- [Pub/Sub: push subscriptions](https://docs.cloud.google.com/pubsub/docs/push)
- [API Gateway: JWT y encabezados hacia el backend](https://docs.cloud.google.com/api-gateway/docs/authenticating-users-jwt)
