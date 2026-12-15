# 2.1. Ejemplos de endpoints y contratos de entrada y salida

[Volver a la actividad](README.md)

## Diseño de recursos

Expondría inicialmente dos operaciones públicas. No expondría directamente las operaciones de reserva y pago a los clientes: forman parte de la coordinación interna de la Saga.

| Método | Recurso | Scope | Resultado |
| --- | --- | --- | --- |
| POST | `/api/v1/orders` | `orders.write` | Aceptar una orden para procesamiento asíncrono. |
| GET | `/api/v1/orders/{orderId}` | `orders.read` | Consultar el estado y los resultados de la orden. |

Un listado paginado y un historial administrativo son extensiones posibles, no necesarias para el contrato mínimo de esta evaluación. El reprocesamiento será una capacidad operacional separada, con permisos y auditoría específicos.

## Creación de una orden

```http
POST /api/v1/orders HTTP/1.1
Authorization: Bearer <access-token>
Content-Type: application/json
Idempotency-Key: 834b80a3-d117-4b9b-a628-61d070926234
```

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

El cliente no decide el identificador de propietario, los precios unitarios ni el estado de la orden. Order API deriva la identidad del token y calcula el importe con datos comerciales autorizados. Se almacena un snapshot de precios, cantidades y moneda para evitar que un cambio posterior del catálogo modifique una orden ya aceptada.

Respuesta después del commit local:

```http
HTTP/1.1 202 Accepted
Location: /api/v1/orders/0195b5e0-0001-7000-8000-000000000001
Content-Type: application/json
Cache-Control: no-store
```

```json
{
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "clientOrderReference": "CHECKOUT-20261215-0001",
  "status": "PENDING_INVENTORY",
  "total": { "amountMinor": 49980, "currency": "CLP" },
  "createdAt": "2026-12-15T16:00:00Z"
}
```

El importe está expresado en unidades menores de la moneda (CLP tiene cero decimales). En USD, por ejemplo, 49980 representaría USD 499,80. Utilizaría `long` para importes minoritarios con límites y aritmética exacta, o `BigDecimal` en el dominio para cálculos que requieran precisión y redondeo explícitos.

`202 Accepted` representa aceptación durable del trabajo, no éxito comercial. Si se hubiera definido exclusivamente una operación de creación de recurso, `201 Created` también sería defendible; elijo 202 porque la operación de negocio es asíncrona y el resultado aún no es definitivo. La cabecera `Location` permite consultar su progreso.

## Consulta de una orden

```http
GET /api/v1/orders/0195b5e0-0001-7000-8000-000000000001 HTTP/1.1
Authorization: Bearer <access-token>
```

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store
```

```json
{
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "clientOrderReference": "CHECKOUT-20261215-0001",
  "status": "CONFIRMED",
  "inventoryStatus": "COMMITTED",
  "paymentStatus": "SUCCEEDED",
  "total": { "amountMinor": 49980, "currency": "CLP" },
  "version": 4,
  "createdAt": "2026-12-15T16:00:00Z",
  "updatedAt": "2026-12-15T16:00:04Z"
}
```

Order API lee exclusivamente sus datos locales. `CONFIRMED` exige pago exitoso e inventario comprometido, conforme a las invariantes del [modelo de dominio](../01-architecture/02-ddd-bounded-contexts.md). El estado puede encontrarse temporalmente desactualizado respecto de los servicios externos por consistencia eventual. Un pago incierto o una compensación en curso se representa mediante estados explícitos; el cliente no debe interpretar un estado pendiente como rechazo. `inventoryStatus` admite `RESTORED` para la restitución administrativa excepcional del stock comprometido, diferenciada de `RELEASED` para reservas activas liberadas.

La consulta filtra por identificador de orden y propietario. Una orden ajena se trata como no encontrada. No se devuelven referencias sensibles de pago.

## Secuencia de interacción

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

El cliente puede consultar aplicando intervalos crecientes y respetando `Retry-After` ante límites o indisponibilidad. No mantendría una conexión HTTP abierta mientras se procesa el pago.

## Referencias

- [RFC 9110 — HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-202-accepted).
- [Contrato OpenAPI](../../contracts/openapi/order-api-v1.yaml).
