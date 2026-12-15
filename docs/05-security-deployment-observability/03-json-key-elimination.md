# 5.3. Eliminación de claves JSON almacenadas en los servicios

[Volver a la actividad](README.md)

La presencia de claves privadas de cuentas de servicio en archivos JSON representa un riesgo de suplantación fuera del entorno original. Un atacante que obtenga una clave válida puede utilizarla hasta su revocación, independientemente de que el contenedor sea eliminado. No resolvería el problema moviendo la misma clave a Secret Manager: reemplazaría la credencial persistente por identidad administrada.

## Plan de remediación

1. Inventariar cuentas, claves activas, imágenes, revisiones Cloud Run, pipelines, variables y archivos de configuración. No imprimir contenido de claves en logs ni tickets.
2. Identificar dónde se usa `GOOGLE_APPLICATION_CREDENTIALS`, inicialización con `GoogleCredentials.fromStream` o configuración equivalente.
3. Crear o asignar identidades de runtime específicas con permisos mínimos y configurar ADC. Migrar los pipelines externos a WIF.
4. Desplegar una revisión canary sin archivos de claves; verificar acceso a Cloud SQL, Pub/Sub, Secret Manager y observabilidad, así como pruebas de acceso denegado.
5. Retirar tráfico de revisiones anteriores, deshabilitar claves antiguas y comprobar que no existan dependencias legítimas restantes. Revocarlas definitivamente una vez validada la migración. Ante evidencia de compromiso, revocar de inmediato y activar respuesta a incidentes, sin esperar el rollout normal.
6. Retirar las claves de imágenes, artifacts, backups operacionales accesibles y repositorios según política de retención. Si estuvieron en Git, tratar las claves como expuestas aunque se borre el archivo; evaluar limpieza de historial por separado.
7. Aplicar políticas organizacionales que impidan creación y carga de claves de cuentas de servicio salvo excepciones justificadas; escanear secretos en CI y revisar Audit Logs.

```mermaid
flowchart LR
    A[Clave JSON persistente] --> B[Inventario y análisis de uso]
    B --> C[ADC runtime / WIF CI]
    C --> D[Canary y pruebas IAM]
    D --> E[Deshabilitar y revocar clave]
    E --> F[Prevención y auditoría]
```

Una configuración JSON de credenciales externas generada temporalmente por WIF no equivale a una clave privada de cuenta de servicio. Aun así debe excluirse de imágenes, logs, artifacts y repositorio; su uso se restringe a la ejecución autorizada.

Criterios de aceptación: ninguna clave privada de cuenta de servicio en runtime ni CI; pruebas funcionales con ADC; claves anteriores revocadas; políticas preventivas y auditoría activas. No se considera completado únicamente por eliminar una variable de entorno.

Referencias: [buenas prácticas de claves](https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys), [identidad Cloud Run](https://docs.cloud.google.com/run/docs/securing/service-identity).
