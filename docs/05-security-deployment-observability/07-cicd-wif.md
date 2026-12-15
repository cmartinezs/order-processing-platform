# 5.7. Pipeline CI/CD mediante Cloud Build o GitHub Actions con WIF

[Volver a la actividad](README.md)

Seleccionaría Cloud Build como alternativa nativa inicial, con identidad de build explícita, y GitHub Actions con WIF cuando el repositorio y el equipo utilicen GitHub como plataforma de entrega. No duplicaría pipelines. Ambos deben respetar los mismos controles y promover el mismo digest validado.

```mermaid
flowchart LR
    PR[Pull request] --> T[Unitarias, integración y contratos]
    T --> Q[Quality gates y revisión]
    Q --> M[Merge protegido]
    M --> B[Build de imagen]
    B --> S[SBOM y escaneo]
    S --> R[Artifact Registry: digest]
    R --> ST[Staging + smoke tests]
    ST --> AP[Aprobación producción]
    AP --> MIG[Migración compatible]
    MIG --> C[Revisión canary]
    C --> V{SLO y validación}
    V -->|OK| P[Promover tráfico]
    V -->|Fallo| RB[Rollback de tráfico]
```

## Pipeline ilustrativo GitHub Actions

El siguiente fragmento muestra build y despliegue de una revisión staging de Order API, no constituye el pipeline completo de producción. Supone repositorio con implementación Maven, variables de entorno GitHub y provider WIF previamente aprovisionados. Los tags de actions son ilustrativos y deben fijarse a commits completos revisados para producción.

```yaml
name: Order API CI/CD
on:
  push:
    branches: [master]
  pull_request:
permissions:
  contents: read
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '21'
          cache: maven
      - run: mvn -B verify
  staging:
    if: github.event_name == 'push' && github.ref == 'refs/heads/master'
    needs: verify
    runs-on: ubuntu-latest
    environment: staging
    permissions:
      contents: read
      id-token: write
    env:
      PROJECT: ${{ vars.GCP_PROJECT }}
      REGION: ${{ vars.GCP_REGION }}
      REPOSITORY: ${{ vars.ARTIFACT_REPOSITORY }}
    steps:
      - uses: actions/checkout@v4
      - uses: google-github-actions/auth@v3
        with:
          workload_identity_provider: ${{ vars.WIF_PROVIDER }}
          service_account: ${{ vars.DEPLOY_SERVICE_ACCOUNT }}
      - uses: google-github-actions/setup-gcloud@v3
      - name: Build and push
        run: |
          gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
          IMAGE="$REGION-docker.pkg.dev/$PROJECT/$REPOSITORY/order-api"
          docker build -t "$IMAGE:$GITHUB_SHA" .
          docker push "$IMAGE:$GITHUB_SHA"
          DIGEST=$(gcloud artifacts docker images describe "$IMAGE:$GITHUB_SHA" --format='value(image_summary.digest)')
          test -n "$DIGEST"
          echo "IMAGE_REF=$IMAGE@$DIGEST" >> "$GITHUB_ENV"
      - name: Deploy candidate (after scan and approval gates)
        run: |
          gcloud run deploy order-api --project="$PROJECT" --region="$REGION" \
            --image="$IMAGE_REF" --no-traffic --tag=candidate
```

El fragmento no implementa por sí mismo el escaneo ni la aprobación: esos gates deben añadirse antes de habilitar despliegues. La revisión etiquetada permite pruebas dirigidas; con ingress restringido, el runner público no puede asumir acceso directo a `run.app`. Ejecutaría smoke tests desde un runner autorizado en la red o mediante una ruta de staging controlada por el balanceador.

Para producción utilizaría identidades separadas de build y despliegue, autorización de entorno y promoción del digest previamente probado, sin reconstrucción. La identidad de build requiere Artifact Registry Writer sobre el repositorio correspondiente; la de deploy, permisos acotados de Cloud Run y `roles/iam.serviceAccountUser` sobre las cuentas runtime autorizadas. No necesita acceso a datos ni secretos. Con Cloud Build asignaría cuentas de servicio explícitas a los triggers y aplicaría controles equivalentes.

Las migraciones Flyway se ejecutarán como job independiente con identidad DDL, evitando que todas las instancias migren simultáneamente al arrancar. Se exigirá estrategia expand/contract compatible con revisiones coexistentes.

Referencias: [WIF con pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines), [Cloud Run rollouts](https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration).
