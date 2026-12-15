# 3.5. Dead Letter Queues y reprocesamiento controlado

[Volver a la actividad](README.md)

## Clasificación de fallos

| Tipo | Ejemplo | Tratamiento |
| --- | --- | --- |
| Negocio | Stock insuficiente, rechazo definitivo de pago | Resultado persistido y evento; ACK |
| Técnico transitorio | PostgreSQL inaccesible, timeout de infraestructura | Reintento limitado con backoff |
| Contrato o dato inválido | Versión incompatible, payload malformado | Cuarentena/DLQ, diagnóstico |
| Resultado externo incierto | Proveedor no responde después del envío | Intención durable y reconciliación; no tratar como rechazo |

La DLQ es una capacidad de recuperación operacional, no una acción compensatoria de la Saga. Un mensaje derivado a DLQ no implica que la orden pueda cancelarse ni que su efecto externo no exista.

## Configuración en Pub/Sub

Cada suscripción crítica tendrá un dead-letter topic dedicado y una suscripción operacional sobre ese topic, configurados antes de activar el flujo. Inicialmente usaría diez intentos de entrega (límite aproximado), backoff de 10 a 600 segundos y una retención de mensajes de siete días; la retención del dead-letter backlog será mayor según el objetivo de recuperación, por ejemplo 14 días. Los permisos del service agent de Pub/Sub deben permitir publicar en el dead-letter topic y consumir la suscripción de origen para que el forwarding funcione correctamente.

Ejemplo conceptual para `inventory-commands-inventory-v1`:

```text
inventory.commands.v1
  -> inventory-commands-inventory-v1
     -> Inventory (push HTTPS autenticado)
     -> inventory-commands-inventory-v1-dlq (dead-letter topic)
        -> inventory-commands-inventory-v1-dlq-ops (suscripción)
```

```mermaid
flowchart TD
    A[Suscripción de negocio] --> B[Consumidor]
    B --> C{Resultado}
    C -->|Commit o duplicado| D[ACK]
    C -->|Fallo técnico| E[Redelivery y backoff]
    E -->|Intentos disponibles| A
    E -->|Límite aproximado| F[Dead-letter topic]
    F --> G[Diagnóstico y autorización]
    G --> H{Reprocesar mismo evento?}
    H -->|Sí| I[Replay dirigido e idempotente]
    I --> B
    H -->|No| J[Corrección o compensación explícita]
```

## Procedimiento de reprocesamiento

1. Detectar mensajes DLQ mediante alertas de cantidad y antigüedad.
2. Inspeccionar de forma segura el mensaje original, su contrato, `eventId`, `operationId`, `correlationId`, suscripción y logs asociados. El forwarding encapsula el mensaje original; no se usa el ID del mensaje envolvente como identidad lógica.
3. Identificar y corregir la causa, verificando el estado actual de la orden, reserva o pago.
4. Autorizar una operación de replay específica, con identidad del operador, motivo, ticket de incidente e identificador del intento.
5. Reenviar al consumidor afectado mediante un canal de replay privado o mecanismo operacional que invoque el mismo caso de uso e Inbox. Evitar republicar indiscriminadamente al topic original cuando existen otros suscriptores que no necesitan el mensaje.
6. Confirmar el resultado durable antes de reconocer el mensaje de recuperación. Si vuelve a fallar, conservarlo para diagnóstico; no crear un ciclo infinito de DLQ y replay.

El canal de replay conservará `eventId`, `operationId` y el contenido original. Un identificador separado de replay permitirá auditar cada ejecución. Si el contenido requiere una corrección semántica, no se modifica silenciosamente el evento original: se registra una operación de remediación o compensación explícita con nueva identidad, autorización y vínculo a la evidencia original.

No se permitirá borrar Inbox, forzar el estado de una orden mediante SQL ni repetir un cobro como mecanismo de soporte. Un pago incierto requiere reconciliación y, en caso necesario, intervención especializada.

## Controles operacionales

El rol de soporte podrá inspeccionar información sanitizada; el rol de ejecución tendrá permiso acotado de replay. Aplicaría rate limiting al reprocesamiento, registro de auditoría, alertas por crecimiento de DLQ y prueba de recuperación periódica. Las órdenes que superen el deadline de Saga se detectarán también por consulta de estado: la ausencia de mensajes en DLQ no demuestra que todos los procesos estén sanos.

## Referencias

- [Pub/Sub: dead-letter topics](https://docs.cloud.google.com/pubsub/docs/dead-letter-topics).
