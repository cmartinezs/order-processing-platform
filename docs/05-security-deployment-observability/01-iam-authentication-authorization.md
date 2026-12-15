# 5.1. Estrategia de autenticación y autorización mediante IAM

[Volver a la actividad](README.md)

Separaría la identidad comercial del cliente de la identidad técnica de las cargas. IAM controla quién puede invocar servicios internos y acceder a recursos GCP; Spring Security controla las operaciones de negocio de la API pública. No son mecanismos intercambiables.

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

La API pública tendrá ingress `internal-and-cloud-load-balancing`, con invocación HTTP pública habilitada en Cloud Run para recibir el token del cliente sin exigir un token Google. El balanceador será su única entrada desde Internet. Spring Security exigirá access token, audience, issuer, scopes y propiedad de la orden, conforme a [2.4](../02-api-design/04-oauth2-oidc.md). No expondré Actuator ni rutas de procesamiento internas en el balanceador.

Los workers utilizarán ingress `internal`, invocación IAM obligatoria y cuentas push y Scheduler específicas. Pub/Sub y Scheduler del mismo proyecto pueden invocar la URL predeterminada `run.app` según las condiciones de ingress de Cloud Run. Validaría esta conectividad antes de liberar. Las rutas administrativas de replay estarán separadas y autorizadas explícitamente; si se necesita aislamiento por ruta, utilizaría otra unidad de despliegue o autorización de aplicación, porque IAM Invoker actúa sobre el servicio completo.

| Principal | Recurso | Permiso inicial |
| --- | --- | --- |
| Order API runtime | Cloud SQL | `roles/cloudsql.client`, `roles/cloudsql.instanceUser` |
| Order API runtime | Secreto de fingerprint HMAC de idempotencia | `roles/secretmanager.secretAccessor` únicamente sobre ese secreto y sus versiones habilitadas |
| Order Worker runtime | Topics de órdenes, comandos de inventario y pagos | `roles/pubsub.publisher` sobre cada topic autorizado |
| Inventory Worker runtime | `inventory.events.v1` | `roles/pubsub.publisher` |
| Payment Worker runtime | `payments.events.v1` y secretos propios | Publisher y `roles/secretmanager.secretAccessor` sobre secretos específicos |
| Notification Worker runtime | Secretos del proveedor de notificación, si aplica | Secret Accessor limitado |
| Cada worker runtime | Cloud SQL y su base lógica | Cloud SQL Client / Instance User y permisos SQL específicos |
| Cuenta push por suscripción | Servicio Cloud Run destino | `roles/run.invoker` sobre ese servicio |
| Cuenta Scheduler | Endpoint de reconciliación autorizado | Invoker sobre servicio específico |

Los consumidores push no necesitan Subscriber sobre el topic para recibir HTTP; el agente administrado de Pub/Sub necesita los permisos propios de entrega y DLQ. No otorgaría Editor, Owner ni acceso global a secretos a identidades de ejecución. Usaría proyectos independientes para producción y no producción, políticas IAM revisadas en IaC, Audit Logs y pruebas negativas de acceso.

Ejemplo de binding en un servicio existente (variables ilustrativas):

```bash
gcloud run services add-iam-policy-binding inventory-worker \
  --region="$REGION" \
  --member="serviceAccount:push-inventory@$PROJECT.iam.gserviceaccount.com" \
  --role=roles/run.invoker
```

Referencias: [Cloud Run ingress](https://docs.cloud.google.com/run/docs/securing/ingress), [autenticación push](https://docs.cloud.google.com/pubsub/docs/authenticate-push-subscriptions), [identidad de servicio](https://docs.cloud.google.com/run/docs/securing/service-identity).
