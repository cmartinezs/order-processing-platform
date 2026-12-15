# 4.3. Configuración de HikariCP y administración de conexiones

[Volver a la actividad](README.md)

El pool debe dimensionarse junto al autoescalado de Cloud Run. Aumentar conexiones sin medir capacidad puede incrementar la contención, los cambios de contexto y la latencia de PostgreSQL, incluso si hay threads disponibles.

## Presupuesto global

Para una instancia física compartida:

```text
Conexiones potenciales = SUM(instancias máximas por despliegue × pool máximo)
Conexiones de aplicación + mantenimiento + despliegue + margen <= capacidad utilizable
```

Ejemplo de dimensionamiento inicial, suponiendo que Cloud SQL permita 300 conexiones utilizables para el cálculo (valor hipotético; confirmar `max_connections`, reservas internas y capacidad efectiva):

| Despliegue | Instancias máximas | Pool máximo | Total |
| --- | ---: | ---: | ---: |
| Order API | 8 | 8 | 64 |
| Order Worker | 4 | 6 | 24 |
| Inventory Worker | 5 | 8 | 40 |
| Payment Worker | 4 | 6 | 24 |
| Notification Worker | 3 | 4 | 12 |
| **Aplicaciones** | | | **164** |
| Mantenimiento y migraciones | | | 16 |
| Margen de picos y revisiones coexistentes | | | 120 |
| **Presupuesto total** | | | **300** |

Cada fila representa un despliegue; si se extraen publicadores o reconciliadores como despliegues adicionales, sus pools deben sumarse. El margen no garantiza por sí solo cubrir dos revisiones completas de todos los servicios. Durante el rollout controlaría el máximo agregado por servicio, el solapamiento real de revisiones y los jobs concurrentes; si una estrategia permite duplicar toda la capacidad, reduciría máximos temporales o aumentaría el presupuesto tras medirlo. Los límites de Cloud Run pueden excederse temporalmente: el diseño no debe depender de ellos como barrera SQL absoluta.

Las bases lógicas comparten el límite físico. Configuraría además límites por rol de conexión, reservando capacidad de operación, y usaría cuentas de mantenimiento separadas. Un límite del motor es una defensa final, no el mecanismo normal de regulación de tráfico.

## Configuración inicial de Order API

```yaml
spring:
  datasource:
    hikari:
      pool-name: order-api-pool
      maximum-pool-size: 8
      minimum-idle: 1
      connection-timeout: 1500
      validation-timeout: 500
      idle-timeout: 60000
      max-lifetime: 1500000
  jpa:
    open-in-view: false
    hibernate:
      ddl-auto: validate
```

Los tiempos Hikari están expresados en milisegundos. `connection-timeout` limita la espera por obtener una conexión, no la duración de una consulta. Configuraría límites independientes para JDBC, sentencias, locks y transacciones (por ejemplo, `lock_timeout` y `statement_timeout` según perfil de operación), alineados con el presupuesto HTTP. Ajustaría max lifetime por debajo de cualquier límite real de vida impuesto por infraestructura; no asumiría que el valor del ejemplo es universal.

Usaría Cloud SQL Java Connector, credenciales administradas e IP privada conforme a la [arquitectura GCP](../01-architecture/05-gcp-components.md). El conector permite establecer conexiones autenticadas y cifradas, pero no sustituye un pool. Evitaría pools adicionales por cada componente dentro de la misma unidad de despliegue.

## Validación de capacidad

Mediría conexiones activas, idle, pendientes, tiempo de adquisición, timeouts, latencia SQL, locks, CPU y conexiones totales. Con la aproximación de Little, 100 transacciones locales por segundo que retienen la conexión 40 ms requieren alrededor de cuatro conexiones activas en promedio para esa carga; la distribución de picos y el tiempo de espera justifican probar diferentes tamaños, no simplemente multiplicar threads.

Si crece la espera del pool, investigaría consultas lentas, transacciones largas y contención antes de aumentar su tamaño. Aplicaría límites de admisión y backpressure para evitar colapsar la base. Mediría también cold starts y reconexiones durante failover.

Referencias: [Cloud SQL — conexión desde Cloud Run](https://docs.cloud.google.com/sql/docs/postgres/connect-run), [Cloud SQL — cuotas y límites](https://docs.cloud.google.com/sql/docs/postgres/quotas), [HikariCP](https://github.com/brettwooldridge/HikariCP).
