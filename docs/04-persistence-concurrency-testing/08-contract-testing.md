# 4.8. Contract testing entre microservicios

[Volver a la actividad](README.md)

Las pruebas unitarias e integración de un servicio no garantizan que otro consumidor interprete correctamente sus mensajes. Aplicaría contract testing como parte del pipeline, utilizando los contratos de las actividades anteriores como fuente de verdad.

| Contrato | Artefacto | Validación |
| --- | --- | --- |
| HTTP público | [OpenAPI v1](../../contracts/openapi/order-api-v1.yaml) | Validación de requests/responses reales, status, encabezados, autenticación y compatibilidad. |
| Mensajería | [AsyncAPI v1](../../contracts/asyncapi/order-processing-v1.yaml) | Validación de envelope, payload, identidad, versiones y canales. |
| Expectativas de consumidor | Contratos Spring Cloud Contract o Pact | Verificación de productor y ejecución de consumidores con stubs/fixtures. |
| Proveedor externo | Contrato del adaptador Payment ACL | WireMock y sandbox del proveedor; validar idempotencia, reconciliación y clasificación de resultados. |

Usaría Spring Cloud Contract para expectativas HTTP o de mensajes cuando aporte valor adicional a las pruebas de esquema. No duplicaría manualmente cada definición OpenAPI/AsyncAPI: generaría fixtures a partir del contrato y mantendría casos semánticos adicionales. Seleccionaría la release train compatible con la versión Spring Boot elegida. Para Pub/Sub implementaría un adaptador de prueba cuando la integración de mensajería elegida no soporte directamente ese transporte; un stub no sustituye al broker real.

## Ejemplo de contrato de integración

| Expectativa de Order Worker | Obligación de Inventory Worker |
| --- | --- |
| Recibir InventoryReserved tras reservar | Emitir un envelope válido con orderId, operationId y reservationId coherentes. |
| Distinguir rechazo comercial | Emitir InventoryRejected con motivo definido, no un fallo técnico genérico. |
| Correlacionar respuesta | Mantener correlationId y referencia de operación correspondiente. |
| Reprocesar de forma segura | Preservar el identificador original de mensaje en un reintento de publicación. |

El productor genera el mensaje usando sus serializadores reales. El verificador lo compara con el esquema publicado; el consumidor procesa una fixture válida usando su deserializador y handler reales. Se comprueba también que un campo opcional nuevo no rompa un consumidor compatible, que versiones no soportadas sean tratadas explícitamente y que un mensaje válido con operación inesperada no provoque una transición indebida.

```mermaid
flowchart LR
    C[Contrato versionado] --> P[Verificación del productor]
    C --> S[Fixtures o stubs]
    S --> T[Pruebas del consumidor]
    P --> G{Gate CI}
    T --> G
    V[Comparación con contrato publicado] --> G
    G -->|Compatible| D[Despliegue autorizado]
```

## Compatibilidad durante despliegues independientes

En cada pull request comprobaría el contrato candidato contra el último contrato publicado y contra las versiones de consumidores aún activas. Un cambio aditivo no debe modificar el significado de campos existentes. Los nuevos valores de enumeración se evalúan explícitamente; si rompen consumidores estrictos, requieren estrategia de evolución. Para cambios incompatibles utilizaría una nueva versión de API o evento, desplegaría primero consumidores compatibles y mantendría ambas versiones durante la migración necesaria.

Los mensajes históricos pueden permanecer en Pub/Sub, DLQ u Outbox; la compatibilidad debe cubrir la ventana acordada de replay, no solo el tráfico nuevo. El proceso de retiro de una versión requiere verificar que no queden consumidores, mensajes pendientes ni operaciones que dependan de ella.

Referencia: [Spring Cloud Contract — Messaging](https://docs.spring.io/spring-cloud-contract/reference/project-features-messaging.html).
