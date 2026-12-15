# 3.7. Circuit Breaker, Retry con backoff exponencial, Bulkhead y timeouts mediante Resilience4j

[Volver a la actividad](README.md)

## Aislamiento de fallos

La primera medida de resiliencia es eliminar dependencias síncronas innecesarias. Order API no espera a Inventory, Payment ni Notification: persiste y responde. Las colas absorben temporalmente variaciones de carga y cada servicio tiene límites de instancias, conexiones y concurrencia propios.

En Payment Worker, el adaptador HTTP del proveedor sí representa una dependencia remota. Usaría Resilience4j con Spring Boot 3.4+ y versiones compatibles fijadas en el BOM/dependencias del proyecto. No supondría compatibilidad de un starter específico con Spring Boot 4 sin verificarla.

| Patrón | Aplicación | Valor inicial a validar |
| --- | --- | --- |
| Circuit Breaker | Suspender llamadas cuando la dependencia está degradada | Ventana 50, mínimo 20, umbral 50%, apertura 30 s |
| Retry | Errores transitorios de operaciones seguras | Hasta 3 intentos incluyendo el inicial |
| Backoff y jitter | Evitar reintentos sincronizados | 250 ms, multiplicador 2, variación aleatoria |
| Bulkhead | Aislar capacidad del proveedor de otros trabajos | 20 llamadas concurrentes por instancia, sin espera |
| Timeout | Acotar conexión, respuesta y presupuesto de ejecución | Conexión 500 ms, respuesta 2 s, presupuesto total 8 s |

## Configuración de ejemplo

```yaml
resilience4j:
  circuitbreaker:
    instances:
      paymentProvider:
        slidingWindowType: COUNT_BASED
        slidingWindowSize: 50
        minimumNumberOfCalls: 20
        failureRateThreshold: 50
        slowCallRateThreshold: 50
        slowCallDurationThreshold: 2s
        waitDurationInOpenState: 30s
        permittedNumberOfCallsInHalfOpenState: 5
  bulkhead:
    instances:
      paymentProvider:
        maxConcurrentCalls: 20
        maxWaitDuration: 0
  timelimiter:
    instances:
      paymentProviderAsync:
        timeoutDuration: 3s
        cancelRunningFuture: true
```

El TimeLimiter se reserva para un adaptador que realmente devuelva `CompletionStage` o un tipo asíncrono compatible. Para Spring MVC y un cliente HTTP bloqueante utilizaría los timeouts del cliente, sin añadir un pool ilimitado de Futures únicamente para aplicar TimeLimiter. La cancelación local de un Future no garantiza que el proveedor detenga un cobro.

Configuro el Retry explícitamente para utilizar backoff exponencial y jitter en operaciones seguras, por ejemplo consultas de estado:

```java
RetryConfig retryConfig = RetryConfig.custom()
    .maxAttempts(3)
    .intervalFunction(IntervalFunction.ofExponentialRandomBackoff(
        250L, 2.0, 0.5))
    .retryOnException(error -> error instanceof SafeTransientException)
    .build();

Retry retry = Retry.of("paymentStatus", retryConfig);
```

`SafeTransientException` representa una clasificación implementada por la ACL, no una excepción existente en Resilience4j. Una consulta de estado puede reintentarse ante ciertos errores transitorios; un cobro o reembolso solo se reintenta con garantía idempotente vigente y siguiendo la reconciliación definida en la [Saga](06-saga-compensation.md). No clasificaría todos los `IOException`, timeouts o respuestas 5xx de un POST como certeza de no ejecución.

Aplicaría decoradores explícitos o una composición comprobada por tests. Cada intento adquiere un permiso Bulkhead, atraviesa el Circuit Breaker y ejecuta la llamada con timeout; libera el permiso antes del backoff. El Retry envuelve esa operación y no reintenta indiscriminadamente `BulkheadFullException` ni `CallNotPermittedException`. Las excepciones de rechazo por aislamiento no deben contabilizarse como fallos del proveedor. El presupuesto total se comprueba antes de iniciar otro intento.

```mermaid
flowchart LR
    A[Trabajo durable] --> R[Retry selectivo y deadline]
    R --> B[Bulkhead]
    B --> C[Circuit Breaker]
    C --> T[Cliente HTTP con timeouts]
    T --> P[Proveedor de pagos]
```

## Política de recuperación y capacidad

| Situación | Acción |
| --- | --- |
| Rechazo de negocio del proveedor | Persistir `FAILED`, emitir PaymentFailed; no retry |
| Timeout después de posible envío | `UNKNOWN`, PaymentPending y reconciliación |
| Circuit Breaker abierto | Posponer operación durable; no reportar fallo comercial |
| Bulkhead saturado | Reprogramar con jitter; no acumular threads ilimitados |
| HTTP 429 | Respetar Retry-After si existe, programar próximo intento |
| Credencial inválida | Alerta y corrección de configuración; no reintento intensivo |

Evitaría amplificar fallos combinando reintentos automáticos del SDK, Resilience4j, Pub/Sub y Saga. Pub/Sub reintenta la entrega de la intención; el worker controla el efecto remoto y conserva el siguiente intento en PostgreSQL. No mantener transacciones abiertas durante la llamada o la espera del backoff.

El Bulkhead local no limita globalmente al proveedor: si se permiten cinco instancias con veinte llamadas simultáneas, la capacidad teórica es cien. Ajustaría max instances y concurrencia al límite acordado con el proveedor y, si se requiere una cuota global estricta, incorporaría un limitador coordinado. También mediría el backlog, aplicar límites de admisión y preservaría capacidad para reconciliaciones y compensaciones, que no deberían quedar bloqueadas por nuevos cobros.

Cloud Monitoring recibirá métricas de circuitos abiertos, llamadas lentas, retries, rechazos del Bulkhead, timeouts, pagos inciertos y antigüedad de intenciones. Validaría los valores con pruebas de carga y de inyección de fallos antes de producción.

## Referencias

- [Resilience4j: Retry](https://resilience4j.readme.io/docs/retry).
- [Resilience4j: integración con Spring Boot](https://resilience4j.readme.io/docs/getting-started-3).
