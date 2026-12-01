# Notas de Entrega — Ausubel Edu `1.0.0-rc.1` (Fase 7)

Versión candidata orientada a sustentación académica y entrega técnica reproducible en entorno 100 % local (`Apple Silicon`, Docker Compose, PostgreSQL 17, Qdrant v1.15.5, FastAPI, Angular 21 LTS y Ollama nativo).

---

## Novedades consolidadas en la Fase 7

### 1. Actualización tecnológica y accesibilidad web
- Actualización controlada de frontend desde Angular 20 a **Angular 21 LTS** (`21.2.26` / `@angular/cli` & `@angular/build` `21.2.31`, Node `v24.21.0`, TypeScript `5.9.3`) realizada en la rama independiente `chore/angular-21`, verificada con `0 vulnerabilities` en `npm audit --omit=dev` e integrada en `main`.
- Corrección de contención horizontal en tablas responsivas (`.data-scroll` y `.catalog-layout` en `styles.scss` / `academic.component.scss`), eliminando el desbordamiento de `71 px` en pantallas móviles (`390 px`).
- Auditoría de accesibilidad (`tests/test_phase7_accessibility.py`): **47/47** vistas desktop y móvil sin desbordamiento (`0 px`), cero entradas sin etiqueta, foco de teclado verificable, regiones activas `role="alert"` / `role="status"` y soporte de `prefers-reduced-motion: reduce`.

### 2. Concurrencia acotada, precalentamiento y estabilidad del Tutor Ausubel
- **Cola local acotada FIFO (`app/tutor/queue.py`):** mantiene `2` inferencias simultáneas, cola de espera acotada (`6` en espera, espera máxima `20 s`), límite de 1 turno concurrente por actor, liberación ante desconexión o cancelación y separación estadística entre uso estudiantil y laboratorio.
- **Estados SSE reales en interfaz:** `Preparando orientación`, `Esperando disponibilidad` (cuando entra en cola), `Consultando material curricular`, `Generando orientación`, `Validando referencias` y `Respuesta disponible`.
- **Precalentamiento sintético (`app/tutor/warmup.py` + panel administrativo):** endpoints `GET /api/health/tutor` y `POST /api/health/preheat` que preparan `qwen3:4b` y `bge-m3:latest` mediante solicitudes sintéticas mínimas, publicando estado en línea, modelos en memoria, cola e incidencias en `#servicios`.
- **Estabilidad `CP-08` y optimización en caliente:** ampliación controlada de reintentos acotados sin historial previo ante compuertas `unsupported`/`citation`/`question`, `keep_alive=10m` y caché LRU acotada para consultas repetidas en caliente, manteniendo intactos el umbral (`0.47`) y las reglas de validación de citas. Resultado: **36/36** ensayos estables en 3 áreas y 4 niveles de pista; media distribuida de **2154,5 ms** (`30/30` atendidas).

### 3. Seguridad integral, protección histórica y continuidad operativa
- **Cifrado histórico de conversaciones:** migración Alembic `20261130_0010` y módulo `app/tutor/protection.py` + `scripts/protect-historical.py` para sellar con AES-256-GCM todas las preguntas, respuestas, preguntas guía y fragmentos de laboratorio (`534` turnos + `292` fuentes en `demo`; `143` turnos + `16` fuentes en `institutional`).
- **Gestión versionada de claves (`app/study/private.py` y `scripts/phase4-keys.py`):** soporte dual de sobres `v1` legados y `AK2` versionados (`k1 -> k2 -> k3...`) con custodia cifrada de respaldos y comando `rewrap` transaccional.
- **Retención técnica configurable (`app/platform/retention.py` y `scripts/retention.py`):** modo vista previa por defecto para 8 categorías operativas, validación de sesiones activas y ejecuciones revisadas, confirmación explícita y registro auditado.
- **Respaldo consolidado y restauración aislada (`scripts/protected-backup.py`):** incluye PostgreSQL, instantáneas de Qdrant, archivos de `/app/storage` y configuración saneada con manifiesto SHA-256 y verificación en contenedores aislados.

### 4. Demostración, sustentación, instalación y manuales
- **Escenarios sintéticos `A`–`D` (`scripts/demo-scenarios.py`):** amplían la cobertura demostrativa sin alterar la semilla persistida `20261130`.
- **Modo sustentación (`scripts/sustentacion.py` y `Makefile`):** bloqueado explícitamente en `institutional`, prepara entorno `demo`, corpus de 3 áreas, meta/sesión de ejemplo, corrida estadística y modelos precalentados.
- **Documentación y paquete candidato:** [`PEDAGOGICAL_VALIDATION.md`](PEDAGOGICAL_VALIDATION.md), 6 manuales completos en Markdown y PDF (`docs/MANUAL_*.{md,pdf}`), documentos de cierre (`FINAL_VALIDATION.md`, `SECURITY_REVIEW.md`, `DEPLOYMENT_READINESS.md`, `KNOWN_LIMITATIONS.md`, `HANDOVER.md`) y empaquetador verificado sin secretos (`scripts/build-release.py`).
