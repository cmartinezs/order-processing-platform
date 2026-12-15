# 05. Seguridad, despliegue y observabilidad en GCP

[Volver al índice principal](../../README.md)

## Resumen

La operación se basa en Cloud Run, Cloud SQL privado, Pub/Sub autenticado e identidades administradas por despliegue. Se elimina el uso de claves JSON persistentes, se aplica mínimo privilegio y se establece una cadena de entrega reproducible por digest, con pruebas y promoción controlada. La observabilidad relaciona solicitudes HTTP, eventos, estados de Saga y operaciones externas mediante logs estructurados, métricas y trazas.

## Supuestos y decisiones

- Se mantiene la arquitectura de [actividad 1](../01-architecture/README.md), con balanceador HTTPS externo, Order API y workers internos separados.
- Cloud Build es la opción nativa inicial; GitHub Actions con WIF es una alternativa equivalente, ilustrada en esta actividad. No se requieren ambos pipelines.
- Los ejemplos de configuración son propuestas; no se ha aprovisionado infraestructura ni ejecutado despliegues.
- Los umbrales, región, capacidad y objetivos de servicio deben validarse con carga y requisitos comerciales reales.

## Índice

1. [Estrategia de autenticación y autorización mediante IAM](01-iam-authentication-authorization.md)
2. [Uso de cuentas de servicio e identidades federadas](02-service-accounts-federation.md)
3. [Eliminación de claves JSON almacenadas en los servicios](03-json-key-elimination.md)
4. [Integración de Secret Manager con Spring Boot](04-secret-manager.md)
5. [Configuración de conectividad hacia Cloud SQL y servicios privados](05-private-connectivity.md)
6. [Estrategia de contenedores Docker multi-stage](06-docker-multi-stage.md)
7. [Pipeline CI/CD mediante Cloud Build o GitHub Actions con WIF](07-cicd-wif.md)
8. [Uso de Artifact Registry](08-artifact-registry.md)
9. [Logging estructurado, métricas, trazas distribuidas y alertas mediante Cloud Logging y Cloud Monitoring](09-observability.md)
10. [Definición de indicadores de disponibilidad y latencia (SLO)](10-slos.md)
