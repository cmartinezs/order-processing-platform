# 2.3. Estrategia de versionado de APIs

[Volver a la actividad](README.md)

## Decisión

Utilizaría versionado por ruta para cambios incompatibles (`/api/v1/orders`, `/api/v2/orders`). Es explícito, fácil de enrutar en el balanceador seleccionado en la actividad 1, facilita el diagnóstico y permite que distintas versiones convivan durante la migración.

No introduciría una versión nueva por cada cambio del código. Diferenciaría:

| Elemento | Ejemplo | Responsabilidad |
| --- | --- | --- |
| Versión pública de API | `/api/v1` | Compatibilidad del contrato REST. |
| Versión del documento OpenAPI | `1.1.0` | Evolución del contrato publicado. |
| Versión del servicio | Tag o digest de imagen | Identificación del software desplegado. |
| Versión de agregado | `version: 4` | Control de concurrencia y evolución del recurso. |
| Versión de evento | `inventory.events.v1` | Evolución independiente de mensajes de integración. |

## Política de cambios

Los cambios compatibles evolucionan dentro de la versión mayor: por ejemplo, agregar un campo opcional de respuesta que los consumidores estén preparados para ignorar. Cambiar el significado de un estado, eliminar un campo requerido, exigir un nuevo parámetro o alterar la semántica de idempotencia requiere evaluar una nueva versión mayor.

Los adaptadores REST v1 y v2 deben traducir sus DTO a los mismos casos de uso cuando la semántica de negocio sea equivalente. No duplicaría el dominio ni crearía bases de datos por cada versión de API.

```mermaid
flowchart LR
    C1[Consumidor v1] --> V1[REST adapter v1]
    C2[Consumidor v2] --> V2[REST adapter v2]
    V1 --> U[CreateOrderUseCase]
    V2 --> U
    U --> D[Dominio Order]
    D --> P[(Orders DB)]
```

## Retiro de una versión

Publicaría una guía de migración, anunciaría la deprecación y acordaría una ventana de convivencia según el impacto real. Durante ella mediría el uso de cada versión, ejecutaría pruebas de contratos para ambas y mantendría compatibilidad de las migraciones de datos. Retiraría v1 solo cuando se cumpla la fecha acordada y los consumidores críticos hayan migrado o exista un plan de excepción aprobado.

No vincularía la identidad de una operación comercial a la versión HTTP. Una orden existente sigue siendo la misma aunque el cliente migre a v2. La referencia comercial única y la estrategia de idempotencia deben evitar duplicados entre versiones; el formato de respuesta se conserva o adapta según la versión contratada, tal como se describe en [idempotencia](06-request-idempotency.md).

La política de pruebas y control de cambios se complementa en [compatibilidad de consumidores](07-consumer-compatibility.md).
