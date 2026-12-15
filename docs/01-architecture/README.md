# 01. Diseño de arquitectura y definición de servicios (12 puntos)

[Volver al índice principal](../../README.md)

## Resumen

Propongo una migración incremental hacia cuatro microservicios delimitados por capacidades de negocio: Order, Inventory, Payment y Notification. El procesamiento de una orden se coordina mediante una Saga orquestada desde Order Service, con transacciones locales, consistencia eventual y comunicación asíncrona mediante Pub/Sub. Los servicios mantienen propiedad exclusiva sobre sus datos y se implementan con arquitectura hexagonal, Java 21 y Spring Boot 3.4+ (una versión soportada y compatible con las dependencias seleccionadas).

La infraestructura inicial será Cloud Run y Cloud SQL para PostgreSQL. Se utilizarán Outbox e Inbox para proteger la publicación y el consumo, y reconciliación para operaciones de pago con resultado incierto. Se prioriza la independencia operacional sin introducir Kubernetes antes de justificarlo.

## Supuestos

- La aceptación de una orden puede separarse de su confirmación comercial; el cliente puede consultar su estado posteriormente.
- Existe una fuente comercial autorizada de productos y precios en el sistema actual. Inicialmente se conserva detrás de un contrato de consulta o proyección local; no se extrae un nuevo servicio de catálogo sin evidencia de necesidad.
- El proveedor de pagos ofrece claves de idempotencia y consulta de transacciones. Si no las ofrece, se restringirán los reintentos de resultado incierto y se requerirá reconciliación asistida.
- La capacidad, latencia, región y presupuesto definitivos se determinarán mediante pruebas y requisitos operacionales. Se asume inicialmente una región con alta disponibilidad zonal para los datos.
- La propuesta describe un diseño objetivo y una estrategia de transición, no una plataforma ya implementada o medida.

## Índice

1. [¿Cómo dividirías las responsabilidades entre los microservicios?](01-service-decomposition.md)
2. [¿Qué bounded contexts identificarías y cómo aplicarías principios de DDD?](02-ddd-bounded-contexts.md)
3. [¿Cómo implementarías arquitectura hexagonal?](03-hexagonal-architecture.md)
4. [¿Qué responsabilidades tendría cada servicio y cómo se comunicarían?](04-service-communication.md)
5. [¿Qué componentes utilizarías de GCP y por qué?](05-gcp-components.md)
6. [¿Cuándo elegirías Cloud Run frente a GKE para esta solución?](06-cloud-run-vs-gke.md)
7. [Diagrama de arquitectura C4 de contexto o contenedores](07-c4-diagram.md)
