# 4.9. Escenarios críticos de prueba

[Volver a la actividad](README.md)

Priorizaría los escenarios asociados a los incidentes descritos en el enunciado y a las invariantes comerciales. Cada caso debe comprobar efectos en la base de datos, mensajes y estado final, no solo respuestas HTTP. Los resultados de la tabla son criterios esperados, no ejecuciones realizadas.

| ID | Escenario y estímulo | Resultado verificable | Nivel |
| --- | --- | --- | --- |
| T01 | Fallo al guardar Outbox tras crear una orden | Rollback de orden, idempotencia y Outbox; ningún 202 confirmado. | Integración PG |
| T02 | Commit correcto y Pub/Sub indisponible | Orden aceptada, evento pendiente durable; se publica al recuperar el broker. | Integración distribuida |
| T03 | Caída tras publicar, antes de marcar PUBLISHED | Replay conserva eventId; consumidor aplica un solo efecto. | Integración distribuida |
| T04 | Dos POST simultáneos con la misma clave y payload | Mismo orderId y respuesta; una orden y dos mensajes iniciales. | Integración PG |
| T05 | Misma clave con payload diferente; nueva clave con referencia comercial existente | 409 en ambos conflictos; no se crea otra orden. | REST + PG |
| T06 | Dos entregas simultáneas del mismo ReserveInventory | Una fila Inbox, una reserva y un único cambio de stock. | Integración PG |
| T07 | Distinto eventId, misma operación de reserva | Se conserva resultado comercial; no se reserva nuevamente. | Integración PG |
| T08 | Dos órdenes compiten por la última unidad | Una RESERVED, otra REJECTED; no hay sobreventa ni reserva parcial. | Integración PG |
| T09 | Fallo después de registrar Inbox, antes de completar reserva | Rollback de Inbox y stock; redelivery puede ejecutar correctamente. | Integración PG |
| T10 | Proveedor realiza el cobro pero pierde la respuesta | PAYMENT_UNKNOWN; reconciliación confirma un único cobro y avanza la Saga. | Integración + simulador |
| T11 | Proveedor rechaza pago definitivamente tras reserva | COMPENSATING hasta InventoryReleased; CANCELLED solo al completar compensación. | E2E |
| T12 | Pago exitoso, compromiso de inventario no resuelto | Nunca CONFIRMED prematuramente; reconciliar y, si corresponde, reembolsar. | E2E |
| T13 | Mensaje inválido enviado a DLQ; corregir causa y reejecutar | Replay autorizado con ID original; sin duplicados de efecto. | GCP de pruebas |
| T14 | Proveedor lento o indisponible, backlog creciente | Circuit Breaker y Bulkhead aíslan dependencia; aceptación HTTP respeta presupuesto hasta aplicar admisión. | Carga + fallos |
| T15 | Token válido sin ownership o scope requerido; push sin identidad autorizada | Rechazo 401/403/404 según política y recurso; cero efectos no autorizados. | Seguridad |
| T16 | Resultados duplicados, tardíos o correspondientes a operación anterior | No se confirma ni cancela una orden con evidencia incorrecta; discrepancia auditada. | Integración Saga |
| T17 | Failover/reinicio de PostgreSQL durante operaciones concurrentes | No hay efectos parciales; recuperación mediante reintentos idempotentes, backlog medido. | Resiliencia GCP |
| T18 | Dos solicitudes de restitución del mismo compromiso, con autorización válida | Un movimiento durable, `on_hand` aumenta una vez, `reserved` no cambia; Order registra evidencia. Sin autorización o con despacho confirmado no hay restitución. | Integración PG + seguridad |
| T19 | Rotar clave HMAC durante la ventana de reintentos | Un replay con clave de idempotencia previa devuelve la respuesta original en todas las revisiones; clave criptográfica faltante no genera otra orden. | REST + PG |

## Escenarios de mayor riesgo: criterios detallados

### T08 — Concurrencia sobre el último stock

**Dado** un SKU con `on_hand = 1`, `reserved = 0`, y dos órdenes diferentes que solicitan una unidad; **cuando** dos transacciones independientes intentan reservar al mismo tiempo; **entonces** una reserva queda RESERVED, la otra REJECTED, y `reserved = 1`. Deben existir dos resultados de negocio correlacionables. El ganador no se fija en la assertion. Se repetirá con varias líneas y orden inverso de SKU para detectar deadlocks y reservas parciales.

### T10 — Pago exitoso con respuesta perdida

**Dado** un proveedor simulado que registra el efecto del cobro por clave idempotente y pierde la primera respuesta; **cuando** el worker vence su timeout o se reinicia antes de guardar el resultado; **entonces** la orden no debe ser cancelada ni iniciar un nuevo cobro comercial. La operación se reconcilia con la misma clave, y el ledger del proveedor demuestra exactamente un cobro neto. La orden avanza a PENDING_STOCK_COMMIT y solamente queda CONFIRMED tras InventoryCommitted.

### T03 — Publicación duplicada y recuperación

**Dado** un evento Outbox reclamado; **cuando** el broker confirma la publicación y el worker cae antes de persistir PUBLISHED; **entonces** otro worker recupera el registro tras vencer el lease. Debe conservarse el identificador de integración y el consumidor no debe repetir el efecto comercial. Comprobar además que un claim token antiguo no puede marcar el trabajo recuperado por otro worker.

## Pruebas no funcionales

Ejecutaría una prueba de carga escalonada (por ejemplo 25, 50, 100 órdenes/s) y otra de saturación, ajustadas a la capacidad medida y al tráfico esperado. Utilizaría k6 o Gatling para REST y generadores controlados para eventos. La carga mantiene claves de idempotencia correctas, referencias únicas y un catálogo con stock suficiente salvo en escenarios específicos. Mediría aceptación HTTP y tiempo completo de Saga por separado.

Durante una degradación inducida del proveedor, observaría p95/p99 de aceptación, tasa de errores, tiempo de recuperación, backlog, Outbox pendiente, conexiones, latencia SQL y estado de pagos inciertos. El criterio no será que todas las órdenes finalicen durante la indisponibilidad, sino que no se pierdan órdenes aceptadas, no se dupliquen cobros/reservas y el sistema recupere su backlog de forma controlada. Los objetivos numéricos de disponibilidad y latencia se definirán en la actividad 5; las cargas anteriores son hipótesis, no una certificación de rendimiento.

## Gates de calidad

- Cada PR: unitarias, pruebas de contratos y Testcontainers para las invariantes locales.
- Antes de staging: migraciones y compatibilidad con versión anterior.
- Antes de producción: E2E, seguridad, pruebas de carga representativas y recuperación de fallos críticos.
- Cualquier duplicación de cobro/reserva, pérdida de orden aceptada o confirmación sin sus precondiciones bloquea el release, aunque se cumpla un objetivo de latencia.

La evidencia incluirá reportes JUnit, métricas y logs correlacionados con cada caso. Esta propuesta define el plan y sus criterios de aceptación; no declara pruebas ejecutadas ni una plataforma ya implementada.
