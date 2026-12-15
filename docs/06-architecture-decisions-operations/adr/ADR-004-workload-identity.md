# ADR-004 — Identidades administradas y federadas sin claves JSON

[Volver al registro de ADRs](../02-architecture-decision-records.md)

**Estado:** Propuesto. **Alcance:** autenticación entre workloads y automatización CI/CD.

## Contexto

Se han detectado claves de cuentas de servicio almacenadas como archivos JSON en ambientes de ejecución. Las credenciales persistentes pueden copiarse, filtrarse o conservar permisos excesivos.

## Alternativas

| Alternativa | Ventajas | Desventajas |
| --- | --- | --- |
| Claves JSON persistentes | Compatibilidad con entornos legacy | Riesgo de exfiltración y rotación compleja |
| Claves JSON almacenadas en Secret Manager | Centraliza acceso y rotación | Mantiene el riesgo de una clave privada exportable y necesidad de identidad inicial |
| Service accounts adjuntas + ADC y WIF | Credenciales temporales, sin claves persistentes | Requiere configurar roles, confianza federada y pruebas de autorización |

## Decisión

Usar cuentas de servicio adjuntas a cada runtime Cloud Run y Application Default Credentials. Para GitHub Actions, federar identidades mediante WIF con condiciones de confianza restrictivas de repositorio y entorno. Cloud Build utiliza una identidad explícita. Secret Manager se reserva para secretos de aplicación que no puedan eliminarse mediante identidad administrada, como credenciales del proveedor externo.

## Consecuencias

Las identidades runtime, build y deploy se separan. Los permisos se asignan por recurso y se auditan. El plan de migración contempla inventario, validación de ADC, revocación de claves antiguas y revisión de posibles exposiciones; eliminar un archivo no revoca la clave.

## Validación y reconsideración

Pruebas positivas y negativas de IAM, autenticación sin archivos de claves, rotación y verificación del acceso de cada cuenta. Toda excepción por proveedor legacy requerirá alcance mínimo, vencimiento, custodia y plan de eliminación. Ver [5.1](../../05-security-deployment-observability/01-iam-authentication-authorization.md) y [5.3](../../05-security-deployment-observability/03-json-key-elimination.md).
