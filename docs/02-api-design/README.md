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

## Diseño de la interfaz pública

| Método y recurso | Permiso | Resultado |
| --- | --- | --- |
| `POST /api/v1/orders` | `orders.write` | `202 Accepted` después del commit local; cabecera `Location` |
| `GET /api/v1/orders/{orderId}` | `orders.read` | `200 OK` con el estado local de una orden propia |

### Ejemplo de creación y consulta

Solicitud representativa:

```json
{
  "clientOrderReference": "CHECKOUT-20261215-0001",
  "items": [
    { "sku": "PRODUCT-001", "quantity": 2 }
  ],
  "currency": "CLP",
  "paymentMethodRef": "pm_example_001"
}
```

Respuesta de aceptación:

```json
{
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "clientOrderReference": "CHECKOUT-20261215-0001",
  "status": "PENDING_INVENTORY",
  "total": { "amountMinor": 49980, "currency": "CLP" },
  "createdAt": "2026-12-15T16:00:00Z"
}
```

El cliente no determina el propietario ni los precios. El servicio deriva el propietario del access token y conserva un snapshot comercial. Los importes se expresan en unidades menores de la moneda. `202` indica aceptación durable, no éxito comercial. La consulta puede devolver `CONFIRMED` solo cuando existe pago exitoso e inventario `COMMITTED`.

```mermaid
sequenceDiagram
    actor C as Cliente
    participant A as Order API
    participant D as Orders DB
    participant W as Order Worker
    C->>A: POST /api/v1/orders + Idempotency-Key
    A->>D: Persistir orden, clave y Outbox
    D-->>A: Commit
    A-->>C: 202 + Location
    W->>D: Recuperar Outbox y coordinar Saga
    Note over W: Reserva, pago, compromiso de inventario
    C->>A: GET /api/v1/orders/id
    A->>D: Consultar orden por propietario
    D-->>A: Estado local
    A-->>C: 200 + estado
```

### Validación, seguridad y errores

| Nivel | Control |
| --- | --- |
| Transporte | JSON, tipos, tamaños y Bean Validation |
| Aplicación | Identidad, scopes, propietario y límites de consumo |
| Dominio | Cantidades, moneda, reglas comerciales y transiciones válidas |

Los errores usan Problem Details (RFC 9457): `400` para solicitudes malformadas, `401` para autenticación inválida, `403` para permisos insuficientes, `404` para recursos inexistentes o ajenos, `409` para conflictos de idempotencia, `422` para reglas de negocio, `429` para límites y `503` para indisponibilidad. Un rechazo posterior del pago se refleja en el estado de la orden, no en un error retroactivo del POST.

### Idempotencia y evolución de contratos

```mermaid
sequenceDiagram
    participant A as Solicitud A
    participant B as Solicitud B
    participant D as PostgreSQL
    A->>D: INSERT clave K
    B->>D: INSERT clave K (espera)
    A->>D: Orden + Outbox + respuesta
    A->>D: COMMIT
    D-->>A: Commit confirmado
    D-->>B: Conflicto, cero filas
    B->>D: SELECT registro confirmado
    D-->>B: Misma respuesta y orderId
```

La clave de idempotencia se acota al cliente y operación; el hash permite distinguir un replay válido de una reutilización incompatible. La referencia comercial `clientOrderReference` protege además la unicidad de negocio más allá de la retención de claves. Ambas se respaldan con restricciones de base de datos y transacciones locales.

OpenAPI 3.1 es la fuente contractual para la API. Se utiliza versionado por ruta para cambios incompatibles, cambios aditivos dentro de una versión, pruebas de contratos y verificación de breaking changes en CI. Los consumidores deben tolerar campos desconocidos y se debe evaluar la evolución de enumeraciones. Spring Security valida firma, issuer, audiencia, vigencia y scopes de access tokens; la autorización por propietario permanece en el caso de uso.
