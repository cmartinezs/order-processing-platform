# 2.4. Seguridad mediante OAuth2 Resource Server / OIDC

[Volver a la actividad](README.md)

## Identidad y autorización

Utilizaría un proveedor de identidad compatible con OpenID Connect. OIDC resuelve la autenticación del usuario; OAuth2 permite obtener access tokens para autorizar el acceso a la API. Order API actuará como Resource Server, no como servidor de autorización.

Para un cliente web o móvil utilizaría Authorization Code con PKCE. Para integraciones máquina a máquina, Client Credentials cuando corresponda. No aceptaría ID tokens como credenciales de acceso a la API.

```mermaid
sequenceDiagram
    actor C as Cliente
    participant I as Identity Provider
    participant L as HTTPS Load Balancer
    participant A as Order API
    C->>I: Autenticación / autorización OAuth2
    I-->>C: Access token
    C->>L: Solicitud con Bearer token
    L->>A: Reenvía Authorization
    Note over A: Validar JWT, audiencia, scope y propietario
    A-->>C: Resultado autorizado
```

Validaría firma, algoritmo permitido, issuer, audience, expiración y not-before cuando exista. La audiencia será exclusiva de Order API o de la plataforma autorizada y el contrato del emisor distinguirá access tokens de otros JWT. Spring Security obtendrá y gestionará las claves públicas del proveedor mediante JWKS.

## Configuración Spring Boot

Dependencias principales: `spring-boot-starter-security` y `spring-boot-starter-oauth2-resource-server`, además de Spring Web y Validation.

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: ${OIDC_ISSUER_URI}
          audiences:
            - ${ORDERS_API_AUDIENCE}
```

```java
@Configuration
@EnableWebSecurity
public class SecurityConfig {

    @Bean
    SecurityFilterChain apiSecurity(HttpSecurity http) throws Exception {
        return http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(session -> session
                .sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers(HttpMethod.POST, "/api/v1/orders")
                    .hasAuthority("SCOPE_orders.write")
                .requestMatchers(HttpMethod.GET, "/api/v1/orders/*")
                    .hasAuthority("SCOPE_orders.read")
                .anyRequest().denyAll())
            .oauth2ResourceServer(oauth -> oauth.jwt(Customizer.withDefaults()))
            .build();
    }
}
```

La configuración se refiere al despliegue público Order API. Deshabilitar CSRF es apropiado bajo el supuesto de que la API es stateless y utiliza únicamente Bearer tokens en el encabezado Authorization, no cookies de autenticación. CORS, si se requiere, se limitará a orígenes, métodos y encabezados autorizados.

## Autorización de negocio

Un scope no otorga acceso a todas las órdenes. El caso de uso resuelve un `customerId` interno a partir de la identidad validada (por ejemplo, issuer y subject con un mapeo autorizado). Para identidades técnicas se define explícitamente qué cliente o cuenta comercial pueden representar; no se confía en un identificador arbitrario de la solicitud.

```java
Order order = repository.findByIdAndCustomerId(orderId, customerId)
    .orElseThrow(OrderNotFoundException::new);
```

El mismo identificador se utiliza para aislar las claves de idempotencia y referencias comerciales. No utilizaría el correo electrónico como identificador de seguridad estable. La API devuelve 404 cuando una orden es ajena o inexistente, sin revelar su existencia a otros clientes.

## Separación de planos de seguridad

| Plano | Identidad y mecanismo |
| --- | --- |
| Cliente hacia Order API | Access token OAuth2 validado por Spring Security. |
| Pub/Sub hacia consumidores internos | Identidad de la cuenta de servicio de push, validada por Cloud Run IAM. |
| Servicio hacia recursos GCP | Identidad de runtime y permisos IAM mínimos. |
| Payment hacia proveedor | Credenciales del proveedor protegidas por Secret Manager. |

Esta separación respeta la [topología de GCP](../01-architecture/05-gcp-components.md): el balanceador no sustituye el Bearer token por un token de servicio. Los consumidores internos no se exponen como rutas públicas de Order API. No propagaría access tokens de usuario mediante Pub/Sub; transportaría únicamente identidad de negocio y metadatos de correlación necesarios, con autorización de publicación IAM.

## Referencias

- [Spring Security — OAuth2 Resource Server JWT](https://docs.spring.io/spring-security/reference/servlet/oauth2/resource-server/jwt.html).
- [Spring Boot — OAuth2](https://docs.spring.io/spring-boot/reference/security/oauth2.html).
