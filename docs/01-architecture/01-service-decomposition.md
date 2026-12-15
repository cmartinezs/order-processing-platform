# 1.1. ¿Cómo dividirías las responsabilidades entre los microservicios?

[Volver a la actividad](README.md)

## Propuesta

Separaría el monolito por capacidades de negocio y límites de consistencia, no por capas técnicas ni por tablas. El criterio principal es que cada servicio pueda evolucionar y escalar de forma independiente, manteniendo las invariantes del dominio que le corresponde.

| Servicio | Responsabilidad principal | Datos propios | Límite de responsabilidad |
| --- | --- | --- | --- |
| Order Service | Crear órdenes, validar reglas comerciales, gestionar su ciclo de vida y coordinar la Saga. | Órdenes, ítems, importes, estado e historial, idempotencia de API. | No modifica stock ni ejecuta cobros directamente. |
| Inventory Service | Consultar disponibilidad, reservar, comprometer y liberar existencias. | Stock por SKU, reservas y movimientos. | No decide el estado comercial de la orden. |
| Payment Service | Gestionar intenciones de pago, cobros, reembolsos y reconciliación con el proveedor. | Operaciones de pago, claves idempotentes, referencias y resultados externos. | No modifica órdenes ni inventario. |
| Notification Service | Notificar cambios de estado y controlar entregas por canal. | Solicitudes de notificación, intentos y resultados. | No condiciona la confirmación de una orden. |

Cada servicio mantiene su propio modelo de datos, migraciones y credenciales. Para reducir costos iniciales, pueden utilizar bases lógicas distintas en una instancia Cloud SQL de alta disponibilidad, con permisos separados. No habrá consultas cruzadas, foreign keys entre contextos ni transacciones que involucren dos servicios. Si la carga o los requisitos de aislamiento lo justifican, las bases podrán migrarse a instancias independientes.

```mermaid
flowchart LR
    C[Cliente] --> O[Order Service]
    O <--> B[Pub/Sub]
    B <--> I[Inventory Service]
    B <--> P[Payment Service]
    B --> N[Notification Service]
    O --> OD[(Orders DB)]
    I --> ID[(Inventory DB)]
    P --> PD[(Payments DB)]
    N --> ND[(Notifications DB)]
    P --> X[Proveedor de pagos]
```

## Justificación

El inventario necesita proteger recursos escasos frente a solicitudes concurrentes; los pagos deben manejar efectos externos cuyo resultado puede ser incierto; las órdenes coordinan reglas comerciales y las notificaciones toleran demoras independientes. Separar estas capacidades permite aplicar distintas estrategias de concurrencia, disponibilidad y recuperación.

Evitaría extraer un microservicio por cada entidad. Tampoco crearía un servicio de orquestación genérico inicialmente: la coordinación de la Saga pertenece al contexto de órdenes y puede implementarse como un componente de aplicación de ese servicio.

## Migración progresiva

Aplicaría Strangler Fig, con el enrutamiento del tráfico como mecanismo de sustitución gradual:

1. Identificar las dependencias actuales, métricas base y propietarios de los datos; introducir contratos y eventos en el monolito.
2. Extraer notificaciones como primer consumidor asíncrono. Incorporar Outbox al productor antes de confiar en estos eventos.
3. Extraer inventario y pagos mediante adaptadores compatibles con el monolito, transfiriendo de forma controlada la autoridad de escritura de cada contexto.
4. Introducir Order Service y su Saga, migrando órdenes nuevas mediante un canario y manteniendo las órdenes en curso bajo su procesador original.
5. Retirar módulos antiguos únicamente después de verificar consistencia, reconciliación y cumplimiento de los criterios operacionales.

Durante la transición usaría backfill y, si corresponde, CDC o eventos para sincronizar proyecciones. Antes del cambio de propietario validaría conteos, saldos y ausencia de operaciones pendientes. No permitiría dos propietarios de escritura sobre el mismo dato. Esta restricción es particularmente importante para evitar sobreventa y dobles cobros durante la migración.
