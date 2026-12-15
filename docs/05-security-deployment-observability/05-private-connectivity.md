# 5.5. Configuración de conectividad hacia Cloud SQL y servicios privados

[Volver a la actividad](README.md)

Desplegaría los servicios y Cloud SQL en la misma región inicial, seleccionada según usuarios, residencia de datos y latencia del proveedor. Cloud SQL PostgreSQL tendrá alta disponibilidad regional, IP privada, backups y PITR. Las bases lógicas de cada contexto podrán compartir inicialmente una instancia física sin compartir propiedad de datos.

```mermaid
flowchart TB
    Internet[Internet] --> LB[External HTTPS Load Balancer]
    LB --> API[Order API: restricted ingress]
    BUS[Pub/Sub push autenticado] --> WORK[Workers internos]
    subgraph VPC[Red VPC]
        SUB[Subred para Direct VPC egress]
        SQL[Cloud SQL PostgreSQL HA: IP privada]
        SUB --> SQL
    end
    API --> SUB
    WORK --> SUB
    WORK -->|HTTPS egress controlado| EXT[Proveedor externo]
```

Configuraría Direct VPC egress desde Cloud Run y conectividad privada de Cloud SQL (Private Service Access o Private Service Connect según topología disponible; escogería PSA para una red inicial que lo soporte). Dimensionaría subred y reglas de firewall; restringiría rutas y acceso por identidad y permisos SQL. El Java Connector cifra y autentica la conexión, pero no crea conectividad de red por sí mismo.

## Ejemplo JDBC con autenticación IAM automática

Dependencias: PostgreSQL JDBC, `com.google.cloud.sql:postgres-socket-factory` y Spring Data JPA. Versiones fijadas mediante gestión de dependencias y pruebas de compatibilidad.

```yaml
spring:
  datasource:
    url: jdbc:postgresql:///${DB_NAME}?cloudSqlInstance=${CLOUD_SQL_INSTANCE}&socketFactory=com.google.cloud.sql.postgres.SocketFactory&ipTypes=PRIVATE&enableIamAuth=true&cloudSqlRefreshStrategy=lazy
    username: ${DB_IAM_USERNAME}
    hikari:
      maximum-pool-size: 8
      minimum-idle: 1
      connection-timeout: 1500
  jpa:
    open-in-view: false
    hibernate:
      ddl-auto: validate
```

El driver/connector utilizará ADC de la cuenta asignada. Se habilitará IAM database authentication en Cloud SQL, se registrará cada cuenta como usuario IAM de PostgreSQL y se asignarán Cloud SQL Client e Instance User con alcance mínimo factible. En PostgreSQL, el username de una cuenta de servicio omite `.gserviceaccount.com` (por ejemplo `order-api@project-id.iam`). Se otorgarán privilegios SQL explícitos para su base y tablas. Si la versión del driver requiere un valor no vacío en password para inicializar, se utilizará un placeholder no secreto conforme al contrato del conector; la autenticación efectiva es mediante tokens temporales.

Separaría roles de migración (DDL) de runtime (DML), revocaría permisos públicos innecesarios de conexión y esquema y prohibiría accesos cruzados. El pool y el máximo de instancias seguirán el [presupuesto de conexiones](../04-persistence-concurrency-testing/03-hikaricp-connections.md).

Para servicios privados mantendría ingress interno y autenticación IAM. Las llamadas directas Cloud Run a Cloud Run que necesiten ingresar como internas deberán usar una ruta reconocida como interna; se validará DNS, VPC y egress. Para el proveedor de pagos utilizaría HTTPS con validación TLS, timeouts y, si exige allowlist de IP, egress `all-traffic` y Cloud NAT con dirección reservada. No abriría Cloud SQL a Internet para simplificar el desarrollo.

Referencias: [Cloud SQL connectors](https://docs.cloud.google.com/sql/docs/postgres/connect-connectors), [IAM database authentication](https://docs.cloud.google.com/sql/docs/postgres/iam-logins), [Cloud Run private networking](https://docs.cloud.google.com/run/docs/securing/private-networking).
