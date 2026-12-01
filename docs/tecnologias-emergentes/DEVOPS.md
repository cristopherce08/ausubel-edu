# DevOps, Contenedorización y Pipelines CI/CD

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*

---

## 1. Estrategia de control de versiones y seguridad previa

- La etiqueta estable de la fase anterior (`v1.0.0-rc.1` en `76d7906` sobre `main`) permanece intacta y sin reescribir historial.
- Todo desarrollo de adaptación al curso se mantiene aislado en la rama `feature/tecnologias-emergentes`.
- Antes de publicar o empaquetar código, se audita automáticamente el árbol rastreado e historial Git (`.local/qa-phase8/git-audit.log` y `scripts/build-release.py --check-only`):
  - **Resultados verificados:** `275` archivos rastreados analizados, `16` patrones de secretos activos verificados (`POSTGRES_PASSWORD`, `AUTOMATION_TOKEN`, `N8N_BASIC_AUTH_PASSWORD`, `N8N_ENCRYPTION_KEY`, contraseñas de cuentas ficticias y encabezados de llave privada), con **`0` secretos ni archivos `.env` / `.key` / `.ausubel-aes` presentes** en el índice ni en el historial completo de commits.
- El envío remoto (`git push`) está bloqueado por política operativa hasta verificación final de higiene y autorización explícita.

---

## 2. Arquitectura de contenedores (`docker-compose.yml`)

El archivo [`docker-compose.yml`](../../docker-compose.yml) separa claramente tres perfiles de operación:

| Perfil | Servicios activados | Propósito | Imagen / Base |
| :--- | :--- | :--- | :--- |
| `demo` | `postgres`, `qdrant`, `backend`, `worker`, `frontend` | Demostración local HTTP (`127.0.0.1:4280`), pruebas `A`–`D` y modo sustentación. | `python:3.12-slim`, `node:24-alpine` -> `nginx:stable-alpine`, `postgres:17-alpine`, `qdrant/qdrant:v1.15.5`. |
| `institutional` | `postgres`, `qdrant`, `backend`, `worker`, `frontend-tls` | Entorno aislado HTTPS (`127.0.0.1:4443`) con TLS autofirmado, HSTS y bloqueo total de automatizaciones. | Misma base endurecida con montaje `institutional.conf` y sin variables `N8N_*`. |
| `automation` | `n8n` (requiere `--profile demo --profile automation`) | Orquestador de procesos `AUT-01`..`AUT-05` sobre red `web` únicamente (`127.0.0.1:5678`). | `docker.n8n.io/n8nio/n8n:1.94.1` (etiqueta de versión fijada). |

Destaca una validación real resuelta durante la integración: al definir `N8N_ENCRYPTION_KEY: ${N8N_ENCRYPTION_KEY:-}` en `docker-compose.yml` en lugar de obligar interpolación en tiempo de parseo YAML (`:?`), el perfil `institutional` y las comprobaciones en CI sin secreto `n8n` operan limpiamente sin requerir variables ficticias de `n8n`, mientras `scripts/configure.py` y `scripts/n8n-bootstrap.py` garantizan la presencia de la clave antes de levantar `automation`.

---

## 3. Pipeline CI en GitHub Actions ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml))

Se diseñaron seis trabajos autónomos ejecutables en `ubuntu-latest` **sin simular pruebas de LLM en la nube**:

1. **`static-and-security`:**
   - `python3 -m compileall -q backend/app backend/alembic scripts tests`
   - `ruff check --select E9 backend/app scripts tests` y `ruff check --select E9,F,B` sobre todos los módulos y scripts nuevos/modificados en Fase 8.
   - `pip check` sobre `backend/requirements.txt` y `python3 scripts/build-release.py --check-only`.
   - Verificación estructural de los 5 archivos `infrastructure/n8n/workflows/AUT-*.json` (presencia de nodos, conexiones, manejador de error y ausencia de credenciales/`docker.sock`/`postgresql://`).
2. **`frontend-angular`:**
   - `npm ci --no-audit --no-fund` (Node `24`).
   - `npm audit --omit=dev --audit-level=high` (`0 vulnerabilities`).
   - `npx tsc --noEmit` y `npm run build` (Angular `21.2.26`), publicando `dist/ausubel-edu` como artefacto `frontend-dist`.
3. **`backend-unit-tests`:**
   - Suite determinista sin base de datos ni Ollama: `test_tutor_queue.py`, `test_phase7_crypto_unit.py`, `test_phase7_retention_unit.py`, `test_research_scoring.py`, `test_statistical_engine.py`, `test_phase8_automations_unit.py` (**42 pruebas unitarias aprobadas en ejecución local**).
4. **`migrations-and-integration`:**
   - Servicios efímeros reales `postgres:17-alpine` (`5432`) y `qdrant/qdrant:v1.15.5` (`6333`).
   - Ejecuta `alembic upgrade head && alembic check` desde cero sobre las 11 migraciones (`20261129_0001`..`20261201_0011`).
   - Ejecuta `pytest tests/test_phase8_ci_integration.py` validando `GET /api/health/live` (`200`), `GET /api/health/ready` (`503` honesto al no existir Ollama en el runner cloud), bloqueo fail-closed `401` sin token y endpoints `AUT-02`, `AUT-03`, `AUT-04` y `AUT-05` contra PostgreSQL y Qdrant reales.
5. **`docker-builds`:**
   - `docker compose --profile demo --profile automation config --quiet` y validación de perfil `institutional`.
   - Construcción de imágenes `./backend` y `./frontend` y carga de artefacto `ci-build-report`.

---

## 4. Evaluación de Runner Local Apple Silicon + Ollama ([`.github/workflows/local-ollama-e2e.yml`](../../.github/workflows/local-ollama-e2e.yml))

Las pruebas que dependen de inferencia real (`Qwen3 4B`), embeddings (`BGE-M3`), precalentamiento GPU unificada, `CP-01..CP-18` y navegación Playwright con n8n **no pueden ni deben ejecutarse ni fingirse en runners hospedados de GitHub**.

| Aspecto | Runner Cloud (`ubuntu-latest`) | Runner Local (`[self-hosted, macOS, ARM64, ausubel-ollama]`) |
| :--- | :--- | :--- |
| **Propósito** | Calidad de código, compilación Angular, migraciones, Docker build, integración BD/Qdrant sin LLM. | Regresión funcional completa (`CP-01..CP-18`), benchmark LLM, estabilidad `CP-08`, `AUT-01..AUT-05` con `n8n` y Playwright Chrome. |
| **Disponibilidad de Ollama** | Ausente (`/api/health/ready` devuelve `503` esperado). | Nativo en `127.0.0.1:11434` con aceleración Metal M4 Pro (`3,2 GB` + `664 MB` VRAM). |
| **Disparador recomendado** | `push`, `pull_request`, `workflow_dispatch`. | Exclusivamente `workflow_dispatch` en estación local controlada (evita riesgos de ejecución de PRs externos sobre host local). |
| **Despliegue cloud** | **Deshabilitado** (sin pasos de deploy a la nube). | **Deshabilitado** (operación 100 % local en `127.0.0.1`). |
