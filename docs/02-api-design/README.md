# 02. Diseño de APIs y procesamiento de órdenes (10 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Order API ofrece una interfaz REST para aceptar órdenes y consultar su progreso. La creación responde `202 Accepted` únicamente después de persistir la orden, el control de idempotencia y los mensajes Outbox. El procesamiento posterior se realiza mediante la Saga definida en la [actividad 1](../01-architecture/04-service-communication.md).

El contrato se especifica en OpenAPI, utiliza OAuth2 Resource Server para validar access tokens y aplica autorización sobre cada recurso. La API permanece desacoplada de Inventory y Payment: sus resultados se reflejan mediante transiciones locales, no mediante consultas síncronas en cascada.

## Supuestos específicos

- La identidad del cliente se obtiene de un access token de un emisor confiable. El identificador interno del cliente es estable incluso si cambia su correo.
- Cada cliente puede generar una referencia comercial estable (`clientOrderReference`) y una clave de idempotencia por solicitud. Ambas cumplen propósitos distintos.
- Los precios y monedas se obtienen de una fuente comercial autorizada, según la arquitectura de la actividad 1. Los importes se expresan como enteros en unidades monetarias menores.
- El proveedor admite una referencia de medio de pago durable, acotada al cliente y al comercio, que no constituye por sí misma una credencial de autenticación. No se reciben datos de tarjeta. Si el proveedor requiere un token sensible, se deberá proteger y sustituir por una referencia segura antes de su distribución interna.
- Los límites de tamaño y retención son propuestas iniciales; deben acordarse con los consumidores y verificarse mediante pruebas.

## Índice

1. [Ejemplos de endpoints y contratos de entrada y salida](01-rest-endpoints-contracts.md)
2. [Validaciones de negocio y manejo de errores](02-business-validation-errors.md)
3. [Estrategia de versionado de APIs](03-api-versioning.md)
4. [Seguridad mediante OAuth2 Resource Server / OIDC](04-oauth2-oidc.md)
5. [Uso de OpenAPI para documentar los contratos](05-openapi.md)
6. [Estrategia de idempotencia para evitar órdenes duplicadas](06-request-idempotency.md)
7. [Compatibilidad entre versiones y consumidores](07-consumer-compatibility.md)

## Artefacto técnico

- [Contrato OpenAPI 3.1 — Order API v1](../../contracts/openapi/order-api-v1.yaml).

Los fragmentos Java, SQL y configuración son propuestas de implementación, no una aplicación desplegada o ejecutada.
