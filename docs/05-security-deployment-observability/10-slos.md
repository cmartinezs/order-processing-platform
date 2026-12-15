# 5.10. Definición de indicadores de disponibilidad y latencia (SLO)

[Volver a la actividad](README.md)

Definiría objetivos observables desde la experiencia del cliente, complementados por objetivos del procesamiento asíncrono. Un `202 Accepted` rápido no implica que la orden termine correctamente. Los valores siguientes son objetivos iniciales de diseño; no constituyen compromisos contractuales ni mediciones reales.

| SLI | Objetivo inicial, ventana móvil 30 días | Medición |
| --- | --- | --- |
| Disponibilidad de creación y consulta | 99,9% de solicitudes elegibles con respuesta correcta | Métricas HTTP en balanceador y API; separar rutas |
| Latencia de creación | 95% de solicitudes exitosas en <= 500 ms | Histograma end-to-end hasta 202 durable |
| Latencia de consulta | 95% de solicitudes exitosas en <= 300 ms | Histograma end-to-end hasta respuesta |
| Finalización comercial | 99% de órdenes aceptadas con resultado terminal válido en <= 60 s | accepted_at frente a confirmed/cancelled_at |
| Publicación Outbox | 99,9% de eventos publicables confirmados en <= 10 s | created_at frente a published_at |
| Integridad comercial | Cero cobros o reservas duplicados y cero stock negativo | reconciliación e invariantes SQL; alerta por cada violación |

Las solicitudes elegibles excluyen tráfico malformado, intentos no autenticados y rechazos legítimos de reglas de negocio, con criterios verificables. Los 5xx y 429 por saturación de capacidad de la plataforma cuentan como fallas; las cuotas contractuales legítimas se registran aparte. Mediría disponibilidad también con probes sintéticas para detectar fallos sin tráfico.

En finalización comercial tanto confirmación como cancelación válida son resultados terminales. `PAYMENT_UNKNOWN`, `COMPENSATING` y `MANUAL_REVIEW` no son estados terminales exitosos a efectos del SLO. Usaría una cohorte de órdenes aceptadas cuyo deadline ya venció para evitar sesgo por excluir órdenes pendientes. Los fallos del proveedor externo se incluyen en el SLO de experiencia de cliente, y se desglosan por causa para atribución; no se excluyen artificialmente.

## Error budget y alertas

```text
SLI disponibilidad = solicitudes buenas / solicitudes elegibles
Error budget = (1 - 0.999) × solicitudes elegibles
Burn rate = tasa observada de errores / 0.001
```

Con 1.000.000 de solicitudes elegibles en 30 días, el presupuesto para el SLO de 99,9% es de 1.000 errores. Como equivalencia solo para disponibilidad basada en tiempo, 99,9% permitiría 43,2 minutos de indisponibilidad en 30 días; no confundir con el presupuesto basado en solicitudes.

Configuraría Cloud Monitoring Service Monitoring para SLIs request-based con métricas de distribución y conteo. Las métricas asíncronas se construirán a partir de transiciones durables o agregaciones idempotentes, incluyendo los casos que superen el deadline sin finalizar.

Alertas iniciales multi-window para el SLO de 99,9%: burn rate 14,4x durante ventanas de 1 h y 5 min; 6x durante 6 h y 30 min. Son umbrales de partida, ajustables al volumen y política de guardia. Cuando se consume el presupuesto de error, priorizaría estabilización sobre cambios de funcionalidades, revisando excepciones para correcciones urgentes.

## Validación de objetivos

Realizaría pruebas de carga con tráfico representativo, bursts, proveedor degradado, failover de Cloud SQL y reentrega de eventos. Mediría cold starts y capacidad de recuperación del backlog. Ajustaría instancias mínimas, pools, concurrencia y límites según evidencia, manteniendo el [presupuesto de conexiones](../04-persistence-concurrency-testing/03-hikaricp-connections.md).

El SLO de integridad expresa una invariante sin tolerancia, no un presupuesto que permita duplicados. Cualquier violación debe generar investigación y reconciliación, independientemente de la disponibilidad HTTP.

Referencias: [Cloud Monitoring SLOs](https://docs.cloud.google.com/stackdriver/docs/solutions/slo-monitoring), [Google SRE Workbook: alerting on SLOs](https://sre.google/workbook/alerting-on-slos/).
