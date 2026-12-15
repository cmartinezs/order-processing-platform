# 5.2. Uso de cuentas de servicio e identidades federadas

[Volver a la actividad](README.md)

Asignaría una cuenta administrada por despliegue: `order-api`, `order-worker`, `inventory-worker`, `payment-worker`, `notification-worker`. Separaría cuentas de invocación push, reconciliación, build, despliegue y migración. El mismo bounded context puede tener varias identidades con permisos diferentes.

En Cloud Run utilizaría Application Default Credentials (ADC) de la identidad asignada al servicio. Las bibliotecas oficiales adquieren credenciales de corta duración automáticamente. Para acceso a una API Google se usan access tokens; para invocar un Cloud Run protegido, ID tokens con audiencia del servicio receptor. No se distribuye el token de usuario final entre workers.

```java
// Ejemplo: biblioteca google-cloud-pubsub; usa ADC del runtime.
Publisher publisher = Publisher.newBuilder(
    TopicName.of(projectId, "orders.events.v1")
).build();
// Reutilizar el cliente; cerrar ordenadamente al apagar el proceso.
```

Workload Identity Federation (WIF) se utilizará para identidades externas a GCP, especialmente GitHub Actions. Un pool y provider OIDC confían en el emisor de GitHub, pero restringen sus claims a la organización, repositorio y flujo autorizados. Google STS intercambia la identidad por credenciales temporales; el pipeline puede impersonar una cuenta dedicada mediante `roles/iam.workloadIdentityUser`. No necesita una clave privada descargable.

```mermaid
sequenceDiagram
    participant G as GitHub Actions
    participant O as GitHub OIDC
    participant T as Google STS / WIF
    participant I as IAM Credentials
    participant R as GCP
    G->>O: Solicitar token OIDC
    O-->>G: Token firmado con claims
    G->>T: Intercambiar token
    T->>T: Validar issuer, audience y condición
    T-->>G: Credencial federada temporal
    G->>I: Impersonar cuenta autorizada
    I-->>G: Access token temporal
    G->>R: Operación IAM autorizada
```

La condición del provider debe limitar `repository_owner_id` y `repository_id` (identificadores estables), rama protegida y contexto de despliegue autorizado. Cuando se utilice un environment de GitHub, validaría su claim y sus reglas de aprobación. No confiaría solo en el nombre del repositorio ni permitiría despliegues desde PRs de forks.

Para desarrollo local utilizaría ADC de usuario o impersonación temporal de una cuenta no productiva. Si posteriormente se migra a GKE, usaría Workload Identity Federation for GKE en lugar de asignar permisos de aplicación a los nodos.

Referencias: [WIF para pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines), [identidad Cloud Run](https://docs.cloud.google.com/run/docs/securing/service-identity).
