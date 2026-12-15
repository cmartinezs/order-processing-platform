# 5.4. Integración de Secret Manager con Spring Boot

[Volver a la actividad](README.md)

Secret Manager almacenará las credenciales que no puedan reemplazarse por IAM, por ejemplo, API key del proveedor de pagos, clave HMAC de idempotencia de Order API y, únicamente si se habilita el adaptador opcional de webhooks, su secreto de verificación. No almacenará claves privadas de cuentas de servicio. Los tokens de pago recibidos de clientes se tratarán como datos sensibles del dominio, no como secretos estáticos de configuración.

Elegiría integración nativa Cloud Run: inyectar versiones explícitas como variables de entorno y resolverlas mediante Spring Boot. Esto evita introducir una dependencia de configuración remota adicional y permite reproducir la revisión desplegada.

```bash
# Fragmento de despliegue del Payment Worker; no contiene valores secretos.
gcloud run services update payment-worker \
  --region="$REGION" \
  --update-secrets=PAYMENT_API_KEY=payment-provider-key:3
```

```yaml
payment:
  provider:
    base-url: ${PAYMENT_PROVIDER_URL}
    api-key: ${PAYMENT_API_KEY}
```

```java
@ConfigurationProperties(prefix = "payment.provider")
@Validated
public class PaymentProviderProperties {
    @NotNull private URI baseUrl;
    @NotBlank private String apiKey;
    // Getters y setters omitidos. No incluir secretos en toString().
}
```

Habilitaría `@ConfigurationPropertiesScan` o `@EnableConfigurationProperties`. La ausencia de una credencial obligatoria debe impedir iniciar una revisión de Payment Worker, no provocar operaciones de pago inválidas. El runtime tendrá `roles/secretmanager.secretAccessor` solo sobre sus secretos; el pipeline puede configurar la referencia sin permiso de leer su contenido.

Como alternativa, Spring Framework on Google Cloud permite importar configuración desde Secret Manager. Debe seleccionarse una versión compatible con la línea Spring Boot adoptada. No combinaría ambas estrategias para el mismo secreto.

## Rotación

Crearía una versión nueva, validaría la revisión en staging, desplegaría canary con la nueva versión y migraría tráfico. Mantendría la versión anterior habilitada durante la ventana de rollback si el proveedor soporta ambas credenciales. Luego la deshabilitaría. Si el proveedor no admite solapamiento, planificaría un corte coordinado y reconciliación de operaciones pendientes. Ante compromiso, la prioridad es revocación y recuperación segura.

Para secretos montados como volumen, una rotación solo es efectiva si la aplicación vuelve a leerlos y actualiza sus clientes; no asumiría recarga automática de propiedades Spring.

No incluiría headers Authorization, tokens, secretos, PAN ni payloads sensibles en logs. Deshabilitaría endpoints Actuator `env` y `configprops` expuestos; evitaría secretos como argumentos de comandos, Docker ARG o archivos de CI.

Referencia: [Secret Manager con Cloud Run](https://docs.cloud.google.com/run/docs/configuring/services/secrets).

## Clave de fingerprint de Order API

La cuenta de servicio de Order API tendrá acceso exclusivamente al secreto `order-idempotency-hmac` (no a secretos de Payment). Una versión nueva de la clave se registra en la configuración junto con su identificador de versión; los registros `hash_version` se verifican con el material asociado a la versión que los originó, incluso durante un despliegue canary. Antes de activar la nueva versión de escritura, todas las revisiones capaces de recibir tráfico deben poder verificar ambas versiones. Mantendría disponibles las claves anteriores durante toda la ventana de idempotencia, incluyendo el margen de rollback. Si una clave no está disponible, se rechaza temporalmente la solicitud sin crear otra orden. Se retiran versiones antiguas solo después de comprobar que ya no hay registros vigentes asociados. La clave y los fingerprints no se exponen en logs. Los permisos se asignan al secreto específico; no al proyecto completo.

En v1, Payment utiliza polling y no necesita `PAYMENT_WEBHOOK_SECRET`. Si se incorpora el adaptador de callbacks, su identidad dedicada recibirá permiso de lectura exclusivamente sobre ese secreto de verificación.
