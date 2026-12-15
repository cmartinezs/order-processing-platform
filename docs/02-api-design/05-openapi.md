# 2.5. Uso de OpenAPI para documentar los contratos

[Volver a la actividad](README.md)

Mantendría un contrato OpenAPI 3.1 versionado en el repositorio, independiente de la implementación Java. Permite acordar los recursos, datos, scopes, errores y semántica de aceptación antes de implementar los adaptadores REST.

**Artefacto:** [order-api-v1.yaml](../../contracts/openapi/order-api-v1.yaml).

El contrato incluye las operaciones POST y GET, encabezado obligatorio de idempotencia, respuesta 202 con `Location`, esquemas reutilizables, errores Problem Details y ejemplos de solicitudes y resultados. El esquema OIDC utiliza una URL ilustrativa que se sustituirá por el proveedor real en cada ambiente.

## Ciclo de trabajo

1. Modificar el contrato junto con las reglas de negocio y revisar los cambios con los consumidores.
2. Validar sintaxis, referencias y restricciones de OpenAPI durante CI.
3. Implementar los DTO y adaptadores REST en Spring Boot, manualmente o mediante generación de interfaces con OpenAPI Generator.
4. Ejecutar pruebas de contrato que verifiquen solicitudes, respuestas, headers, seguridad y errores.
5. Publicar la documentación versionada mediante Swagger UI o Redoc, con acceso controlado cuando corresponda.

Preferiría contract-first para los límites públicos. Si se utiliza springdoc-openapi para generar una especificación desde la aplicación, compararía el resultado con el contrato acordado en CI para detectar divergencias, evitando mantener dos definiciones incompatibles.

```mermaid
flowchart LR
    S[OpenAPI versionado] --> L[Lint y revisión de cambios]
    L --> I[Implementación REST]
    I --> T[Pruebas de contrato]
    S --> T
    T --> P[Publicación y release]
```

## Ejemplo de verificación en CI

```bash
# Herramientas y versiones fijadas en el lockfile o imagen de CI
npx --no-install redocly lint contracts/openapi/order-api-v1.yaml
# Comparar con el contrato de la última versión publicada
oasdiff breaking baseline/order-api-v1.yaml contracts/openapi/order-api-v1.yaml
```

Las herramientas deben instalarse y fijarse previamente en el pipeline; el baseline debe obtenerse de un tag o artefacto confiable del último release. Los comandos son ilustrativos y no constituyen un pipeline ejecutado.

OpenAPI documenta y valida la superficie HTTP; no demuestra por sí solo el cumplimiento de invariantes, transacciones ni idempotencia. Estas propiedades requieren pruebas de comportamiento y persistencia. Para los mensajes asíncronos usaría contratos de eventos independientes (AsyncAPI y esquemas de payload) en la actividad correspondiente.

## Referencia

- [OpenAPI Specification 3.1](https://spec.openapis.org/oas/v3.1.0.html).
