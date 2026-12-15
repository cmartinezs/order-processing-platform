# 4.2. Manejo de transacciones y consistencia de datos

[Volver a la actividad](README.md)

## Límite transaccional

Aplicaría transacciones ACID locales por caso de uso, con aislamiento PostgreSQL `READ COMMITTED` como punto de partida. La consistencia entre contextos es eventual y se coordina mediante la Saga establecida en la actividad 3; no se utilizan XA ni transacciones que crucen servicios.

| Operación | Cambios dentro de una transacción local |
| --- | --- |
| Aceptar orden | Idempotencia, orden, líneas, estado inicial, Saga, historial y Outbox |
| Procesar resultado de inventario o pago | Inbox, validación de transición, orden, Saga, historial y siguiente Outbox |
| Reservar inventario | Inbox, reserva, líneas, stock y evento de resultado |
| Registrar intención de pago | Inbox e intención durable; todavía sin llamada HTTP externa |
| Registrar resultado de pago | Resultado, referencia externa y Outbox |
| Reclamar Outbox | Lease y claim token; publicación posterior fuera de la transacción |

```mermaid
sequenceDiagram
    participant H as Adaptador HTTP o push
    participant T as Decorador transaccional
    participant D as PostgreSQL
    H->>T: Ejecutar caso de uso
    T->>D: BEGIN
    T->>D: Validar identidad, estado y efectos
    T->>D: Persistir cambios e Inbox/Outbox
    alt Operación válida
        T->>D: COMMIT
        T-->>H: Resultado confirmado
        Note over H: 202 REST o 204 push
    else Excepción técnica
        T->>D: ROLLBACK
        T-->>H: Error recuperable
    end
```

El decorador de Spring rodeará el caso de uso, conservando el dominio independiente de infraestructura. Se configura como bean invocado a través del proxy o mediante TransactionTemplate. No confiaría en `@Transactional` sobre una invocación interna al mismo objeto. Las excepciones técnicas que deban causar rollback serán propagadas; las checked exceptions tendrán política explícita.

## Control de concurrencia

| Recurso | Mecanismo principal | Justificación |
| --- | --- | --- |
| Creación de orden | UNIQUE y `INSERT ... ON CONFLICT DO NOTHING` | Arbitra carreras incluso entre instancias diferentes. |
| Orden/Saga | Bloqueo de fila y validación de operación esperada; `@Version` como defensa | Serializa transiciones incompatibles por orden. |
| Inventario | Bloqueos de filas por SKU en orden determinista y UPDATE condicional | Protege disponibilidad y evita reservas parciales. |
| Publicador Outbox | `FOR UPDATE SKIP LOCKED` y leases | Permite procesamiento paralelo de trabajo independiente. |
| Pago externo | Identidad única, lease, claim token y reconciliación | No mantiene locks mientras espera al proveedor. |

Ejemplo de bloqueo mediante Spring Data JPA (fragmento):

```java
@Lock(LockModeType.PESSIMISTIC_WRITE)
@Query("select o from OrderEntity o where o.id = :id")
Optional<OrderEntity> findForTransition(@Param("id") UUID id);
```

Para procesar una transición, el handler registra Inbox, bloquea primero la orden y luego su Saga en un orden fijo, valida estado e identidad de operación, y confirma todos los cambios juntos. Si se detecta un conflicto optimista o un deadlock, se revierte y reintenta la unidad completa en una nueva transacción con backoff acotado. No se reintenta una sentencia dentro de una transacción abortada.

`READ COMMITTED` no protege automáticamente invariantes de lectura-modificación-escritura; por eso se usan restricciones y locks explícitos. Consideraría `SERIALIZABLE` solo para invariantes complejas que no puedan garantizarse de otra forma, contabilizando abortos de serialización y su efecto bajo carga. No usaría un bloqueo Java `synchronized` para proteger recursos compartidos entre instancias.

Las transacciones tendrán límites de tiempo y de espera por locks. Un rechazo de negocio (sin stock, transición inválida definitiva) se representa como resultado cuando corresponde; un fallo técnico hace rollback. No ejecutar llamadas HTTP, publicación de mensajes ni esperas de backoff manteniendo conexiones o bloqueos.

## Garantías verificables

- No existe orden aceptada sin sus intenciones Outbox.
- No existe Inbox confirmado sin el efecto local correspondiente.
- `reserved` nunca supera `on_hand` y ninguna reserva se aplica parcialmente.
- `CONFIRMED` exige `PaymentSucceeded` e `InventoryCommitted` válidos para la operación esperada.
- Un resultado externo incierto no se interpreta como rechazo definitivo.

Estas garantías son criterios de aceptación para las [pruebas críticas](09-critical-test-scenarios.md), no resultados ya comprobados.

Referencia: [PostgreSQL — Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html) y [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html).
