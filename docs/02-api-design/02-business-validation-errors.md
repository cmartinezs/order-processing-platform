# 2.2. Validaciones de negocio y manejo de errores

[Volver a la actividad](README.md)

## Validación por responsabilidad

No concentraría todas las reglas en el controlador REST. Diferenciaría validación sintáctica, validación de aplicación, invariantes de dominio y validaciones cuya autoridad corresponde a otro contexto.

| Capa | Validación | Ejemplo |
| --- | --- | --- |
| Adaptador REST | Estructura, tipos, tamaño y formato | JSON válido, máximo 100 ítems, cantidades entre 1 y 1000. |
| Aplicación | Identidad, autorización, idempotencia y acceso a información comercial | Cliente autorizado; clave válida; catálogo disponible y vigente. |
| Dominio Order | Invariantes comerciales | SKU válido, sin líneas duplicadas, moneda admitida, importe calculado exacto y dentro del límite comercial. |
| Inventory | Invariantes de existencias | Disponibilidad efectiva y reserva atómica. |
| Payment | Invariantes de pago | Referencia habilitada para el cliente, importe autorizado y control de intentos. |

Los límites de cantidad son ilustrativos. Se revisarán según el dominio. La disponibilidad de stock no puede garantizarse mediante una consulta previa al POST; la reserva atómica en Inventory es la autoridad definitiva. Si el catálogo autorizado se encuentra inaccesible o su proyección excede la antigüedad permitida, rechazaría temporalmente la creación con 503 en lugar de aceptar un importe desconocido.

Ejemplo de DTO Java 21 con Jakarta Bean Validation:

```java
public record CreateOrderRequest(
    @NotBlank @Size(max = 100) String clientOrderReference,
    @NotEmpty @Size(max = 100)
    List<@NotNull @Valid OrderItemRequest> items,
    @NotNull @Pattern(regexp = "CLP|USD") String currency,
    @NotBlank @Size(max = 200) String paymentMethodRef
) {}

public record OrderItemRequest(
    @NotNull @Pattern(regexp = "[A-Z0-9_-]{1,64}") String sku,
    @Min(1) @Max(1000) int quantity
) {}
```

El DTO no reemplaza el modelo de dominio. El caso de uso verifica los SKU, precios, moneda, ausencia de duplicados y las restricciones comerciales. Las referencias externas y encabezados se validan y acotan antes de persistir. Las monedas CLP y USD son un ejemplo de lista inicial configurable.

## Contrato de errores

Utilizaría `application/problem+json` conforme a RFC 9457, con `type`, `title`, `status`, `detail`, `instance` y extensiones estables de aplicación. El código de error será procesable por máquinas; el texto descriptivo puede variar sin afectar al consumidor.

```json
{
  "type": "urn:problem:order:invalid-quantity",
  "title": "Invalid order request",
  "status": 422,
  "detail": "One or more items violate order rules.",
  "instance": "/api/v1/orders",
  "code": "INVALID_QUANTITY",
  "traceId": "4bf92f3577b34da6a3ce929d0e0e4736"
}
```

| HTTP | Caso | Acción del consumidor |
| --- | --- | --- |
| 400 | JSON inválido, tipos incorrectos o encabezado obligatorio ausente/inválido | Corregir contrato. |
| 401 | Access token ausente, expirado o inválido | Obtener token válido. |
| 403 | Scope insuficiente | Solicitar autorización. |
| 404 | Orden inexistente o perteneciente a otro cliente | No asumir acceso al recurso. |
| 409 | Clave reutilizada con otra solicitud o referencia comercial duplicada | Revisar solicitud; no generar claves nuevas para evadir el conflicto. |
| 422 | Datos bien formados que incumplen restricciones de valor o reglas de negocio | Corregir datos. |
| 429 | Límite de solicitudes alcanzado | Esperar según `Retry-After` cuando esté presente. |
| 500 | Error inesperado interno | Consultar o reintentar de manera acotada con la misma clave. |
| 503 | Dependencia indispensable o capacidad temporalmente indisponible | Reintentar con la misma clave y backoff. |

Un inventario insuficiente o un rechazo de pago detectado después del 202 modifica el estado de la orden; no genera retroactivamente un error HTTP de creación.

## Implementación en Spring

Usaría `@RestControllerAdvice` para mapear excepciones de aplicación y dominio, sin exponer stack traces, SQL ni detalles del proveedor.

```java
@RestControllerAdvice
public class OrderExceptionHandler {
    @ExceptionHandler(InvalidOrderException.class)
    ResponseEntity<ProblemDetail> invalidOrder(InvalidOrderException ex) {
        var problem = ProblemDetail.forStatusAndDetail(
            HttpStatus.UNPROCESSABLE_ENTITY,
            "The order violates business rules.");
        problem.setType(URI.create("urn:problem:order:invalid"));
        problem.setTitle("Invalid order");
        problem.setProperty("code", ex.errorCode());
        return ResponseEntity.unprocessableEntity().body(problem);
    }
}
```

El fragmento ilustra el mapeo de errores de dominio. Configuraría adicionalmente handlers para errores de deserialización (400), Bean Validation (422), conflictos (409) y excepciones técnicas. Los errores de autenticación/autorización se originan en los filtros de Spring Security, por lo que implementaría `AuthenticationEntryPoint` y `AccessDeniedHandler` para el mismo formato, preservando `WWW-Authenticate` cuando corresponda. La instrumentación incorporará `traceId` si está disponible. Los rechazos emitidos por infraestructura antes de llegar al servicio pueden utilizar otro formato y no deben asumirse como Problem Details.

## Referencias

- [RFC 9457 — Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html).
- [Contrato OpenAPI](../../contracts/openapi/order-api-v1.yaml).
