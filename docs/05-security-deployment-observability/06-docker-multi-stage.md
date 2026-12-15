# 5.6. Estrategia de contenedores Docker multi-stage

[Volver a la actividad](README.md)

Utilizaría Java 21 y Spring Boot 3.4+ en una línea soportada al implementar, con versiones fijadas y BOM compatible. Separaría el ambiente de compilación del runtime para evitar incluir Maven, herramientas de desarrollo y código fuente en la imagen final.

Ejemplo para un microservicio Maven, suponiendo que el build define `finalName=application` y genera `target/application.jar` mediante Spring Boot Maven Plugin:

```dockerfile
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /workspace
COPY pom.xml .
RUN mvn -B dependency:go-offline
COPY src ./src
RUN mvn -B -DskipTests package

FROM eclipse-temurin:21-jre AS runtime
WORKDIR /app
COPY --from=build --chown=10001:10001 /workspace/target/application.jar /app/application.jar
USER 10001:10001
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=70.0 -XX:+ExitOnOutOfMemoryError"
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/application.jar"]
```

El pipeline ejecutará `mvn verify` con pruebas unitarias, integración y contratos antes del build de imagen. El `skipTests` del ejemplo evita repetir pruebas durante el empaquetado, no permite omitir el quality gate. Si existen módulos Maven, el Dockerfile deberá incorporar los POM y fuentes necesarios. Las imágenes base se fijarán por digest en producción y serán actualizadas mediante PRs auditables.

```yaml
server:
  port: ${PORT:8080}
  shutdown: graceful
spring:
  lifecycle:
    timeout-per-shutdown-phase: 8s
management:
  endpoints:
    web:
      exposure:
        include: health
  endpoint:
    health:
      probes:
        enabled: true
      show-details: never
```

Cloud Run requiere escuchar en la interfaz de red del contenedor y puerto configurado. Configuraría startup y liveness probes con rutas específicas, sin usar fallos transitorios del proveedor o PostgreSQL como causa automática de reinicio de todas las instancias. Aseguraría que las rutas de salud necesarias sean accesibles a las sondas según configuración y no revelen detalles. Los workers dejarán de reclamar trabajo durante el apagado; operaciones incompletas podrán recuperarse por leases o redelivery. No dependería de que siempre finalicen antes de que termine el período de gracia.

Usaría `.dockerignore` para excluir `.git`, builds locales, archivos de credenciales, `.env`, IDE y configuraciones privadas. Nunca utilizaría `ARG` o `COPY` para secretos. Ejecutaría escaneo de vulnerabilidades, generación de SBOM y revisión de imágenes base; mediría cold starts, memoria, CPU y latencia antes de considerar AOT o imágenes nativas. La JVM requiere margen para memoria nativa, threads y buffers, no solo heap.

Referencia: [Cloud Run container runtime contract](https://docs.cloud.google.com/run/docs/container-contract), [Docker multi-stage](https://docs.docker.com/build/building/multi-stage/).
