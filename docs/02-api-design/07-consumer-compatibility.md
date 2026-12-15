# 2.7. ¿Cómo garantizarías la compatibilidad entre versiones y consumidores?

[Volver a la actividad](README.md)

La compatibilidad no es únicamente mantener la misma URL o validar que un JSON cumpla un esquema. También implica preservar el significado de los campos, los códigos HTTP, la autorización, la idempotencia y el comportamiento observable del procesamiento.

## Reglas de evolución

| Cambio | Tratamiento |
| --- | --- |
| Agregar campo opcional a una respuesta | Compatible si los clientes toleran propiedades desconocidas. |
| Agregar parámetro opcional con comportamiento por defecto equivalente | Compatible tras verificar consumidores existentes. |
| Eliminar campo, cambiar tipo o hacer obligatorio un dato antes opcional | Incompatible; nueva versión mayor o transición explícita. |
| Agregar un estado de orden | Riesgo de romper enums cerrados y lógica de negocio; comunicarlo y probar consumidores antes de liberar. |
| Cambiar unidades monetarias, semántica de un estado o política idempotente | Incompatible aunque el esquema mantenga los mismos tipos. |
| Cambiar scopes requeridos o política de acceso | Cambio de comportamiento que requiere coordinación y pruebas de autorización. |

Los consumidores deben manejar estados desconocidos sin asumir éxito o fracaso. Para estados nuevos que representen situaciones comerciales distintas, exigiría un cambio de contrato acordado si no existe un comportamiento seguro de fallback.

## Controles de CI/CD

- Validación OpenAPI y análisis de breaking changes comparando contra la última versión publicada.
- Contract testing orientado al consumidor mediante Pact o Spring Cloud Contract, especialmente para los escenarios que realmente utiliza cada integración.
- Pruebas del proveedor que verifican contratos contra la implementación candidata, no solo contra mocks.
- Pruebas semánticas para garantizar que se mantiene la aceptación asíncrona, propiedad del recurso, deduplicación y representación de estados.

```mermaid
flowchart TD
    C[Cambio propuesto] --> D[Comparar OpenAPI con baseline]
    D --> Q{Cambio incompatible?}
    Q -->|Sí| V[Nueva versión o rediseño compatible]
    Q -->|No| T[Pruebas de contratos de consumidores]
    V --> T
    T --> R{Contratos y pruebas OK?}
    R -->|No| F[Corregir antes de publicar]
    R -->|Sí| P[Release progresivo]
```

## Compatibilidad durante despliegues

Aplicaría expand-and-contract a cambios de persistencia: primero agregar columnas o estructuras compatibles, migrar datos, desplegar software que soporte ambos formatos y finalmente retirar lo obsoleto. Esto permite la convivencia de revisiones Cloud Run y evita que un rollback de software encuentre un esquema incompatible.

Los adaptadores HTTP antiguos permanecerán activos durante la transición acordada. Los eventos se versionarán independientemente y mantendrán identificadores de operación estables. Las versiones vieja y nueva no deben crear una segunda orden, un segundo pago o una segunda reserva para la misma operación lógica.

## Evidencia de aceptación

Antes de liberar una versión, exigiría que el contrato publicado sea validado, que las pruebas del proveedor y consumidores críticos pasen, que los escenarios de autorización e idempotencia sean consistentes y que exista un plan de migración y rollback. Un diff de OpenAPI exitoso no autoriza por sí solo un cambio semántico.

El objetivo es permitir la evolución de servicios y clientes de manera independiente, sin convertir cada modificación interna en una migración coordinada de toda la plataforma.
