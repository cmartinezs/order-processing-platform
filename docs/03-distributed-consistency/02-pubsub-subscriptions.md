# 3.2. Google Cloud Pub/Sub y sus mecanismos de suscripción

[Volver a la actividad](README.md)

## Topología de mensajería

Mantendría los topics definidos en la actividad 1. Los comandos tienen un destinatario de negocio; los eventos representan hechos y pueden ser consumidos por varias aplicaciones sin modificar al productor.

| Topic | Publicador | Suscripción | Consumidor |
| --- | --- | --- | --- |
| `inventory.commands.v1` | Order Worker | `inventory-commands-inventory-v1` | Inventory |
| `inventory.events.v1` | Inventory | `inventory-events-order-v1` | Order Worker |
| `payments.commands.v1` | Order Worker | `payments-commands-payment-v1` | Payment |
| `payments.events.v1` | Payment | `payments-events-order-v1` | Order Worker |
| `orders.events.v1` | Order Worker | `orders-events-notification-v1` | Notification |

Cada aplicación interesada crea una suscripción independiente. Varias réplicas del mismo consumidor comparten la misma suscripción para distribuir trabajo; no se crea una suscripción por instancia.

```mermaid
flowchart LR
    O[Order Worker] --> IC[inventory.commands.v1]
    IC --> I[Inventory]
    I --> IE[inventory.events.v1]
    IE --> O
    O --> PC[payments.commands.v1]
    PC --> P[Payment]
    P --> PE[payments.events.v1]
    PE --> O
    O --> OE[orders.events.v1]
    OE --> N[Notification]
    OE -. futuro .-> A[Analytics]
```

## Push frente a pull

| Modalidad | Características | Decisión |
| --- | --- | --- |
| Push | Pub/Sub invoca un endpoint HTTPS; confirmación por respuesta HTTP. | Inicial para consumidores Cloud Run privados. |
| Pull / StreamingPull | El consumidor controla recuperación, ACK, flow control y concurrencia. | Alternativa si se requiere procesamiento sostenido, control fino o exactly-once regional de entrega. |
| Export | Exportación administrada hacia servicios compatibles de GCP. | No corresponde al procesamiento de negocio. |

En push utilizaría endpoints específicos por suscripción y una cuenta de servicio de invocación con `roles/run.invoker` sobre el servicio destino. Pub/Sub genera el token OIDC de invocación; su service agent requiere los permisos para generar dicho token. Cloud Run valida la identidad en su frontera IAM. El runtime utiliza otra cuenta de servicio, con permisos de publicación únicamente sobre sus topics autorizados.

El adaptador procesa el envelope push, decodifica `message.data`, valida el contrato y ejecuta el caso de uso. Responde `204` después del commit local; ante error transitorio devuelve un código no exitoso. No espera el cobro externo para confirmar un comando de pago: persiste antes una intención durable.

Configuración inicial por suscripción: ack deadline de 30 segundos, política de reintento con backoff de 10 a 600 segundos, retención de siete días y dead-letter topic propio con diez intentos aproximados. Se ajustará por medición. El timeout HTTP y los límites de ejecución del handler serán inferiores al ack deadline, con margen. Un fallo no debe bloquear todos los consumidores.

## Contrato de integración

Utilizaría un envelope uniforme (contrato propio, no afirmo conformidad completa con CloudEvents). El identificador de transporte de Pub/Sub se conserva para diagnóstico, pero no se utiliza como identidad de negocio.

```json
{
  "eventId": "ef61c18a-bf58-486b-9301-45f35dc6b7ef",
  "messageType": "InventoryReserved",
  "schemaVersion": 1,
  "source": "inventory",
  "aggregateId": "f312b358-3e1a-440e-acb5-b075221116b8",
  "aggregateVersion": 1,
  "orderId": "0195b5e0-0001-7000-8000-000000000001",
  "correlationId": "0195b5e0-0001-7000-8000-000000000001",
  "causationId": "6f43b0d1-1b78-43f9-a798-21fe57b1ee71",
  "operationId": "reserve:0195b5e0-0001-7000-8000-000000000001",
  "occurredAt": "2026-12-15T16:00:01Z",
  "data": {
    "reservationId": "f312b358-3e1a-440e-acb5-b075221116b8"
  }
}
```

`aggregateVersion` pertenece al agregado productor; no se compara globalmente con la versión de la orden. `operationId` identifica la operación comercial; `causationId` enlaza la causa inmediata y `correlationId` permite reconstruir el flujo completo.

Propagaría el contexto W3C Trace Context mediante atributos de mensaje. Los datos se limitan a lo necesario: no se incluyen tokens de acceso, credenciales ni datos de tarjeta; `paymentMethodRef` solo se utiliza bajo el supuesto de seguridad establecido en la actividad 2.

Documentaría mensajes y canales con [AsyncAPI](../../contracts/asyncapi/order-processing-v1.yaml), validación de esquemas y pruebas de compatibilidad. Los cambios incompatibles requieren una nueva versión de contrato y un período de coexistencia. Pub/Sub no valida automáticamente todos estos esquemas JSON por el hecho de documentarlos en AsyncAPI; productores y consumidores implementarán la validación correspondiente.

## Referencias

- [Pub/Sub: tipos de suscripción](https://docs.cloud.google.com/pubsub/docs/subscription-overview).
- [Pub/Sub: propiedades de suscripción](https://docs.cloud.google.com/pubsub/docs/subscription-properties).
- [Pub/Sub: creación de suscripciones push](https://docs.cloud.google.com/pubsub/docs/create-push-subscription).
