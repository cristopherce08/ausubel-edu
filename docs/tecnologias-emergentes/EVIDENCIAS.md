# Evidencias Verificables — Tecnologías Emergentes

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*  
**Rama:** `feature/tecnologias-emergentes` *(etiqueta `v1.0.0-rc.1` conservada intacta en `76d7906`)*.

---

## 1. Inventario de artefactos añadidos o adaptados

| Categoría | Archivo / Ruta | Propósito verificable |
| :--- | :--- | :--- |
| **Workflows CI/CD** | [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | Validación sin LLM (Ruff, `compileall`, `build-release.py --check-only`, Angular 21, `npm audit`, 42 tests unitarios, migraciones Alembic e integración en `postgres:17-alpine` + `qdrant:v1.15.5`, compilación Docker). |
| **Runner local Ollama** | [`.github/workflows/local-ollama-e2e.yml`](../../.github/workflows/local-ollama-e2e.yml) | Workflow `workflow_dispatch` para runner `[self-hosted, macOS, ARM64, ausubel-ollama]` cuando se validen Ollama + `n8n` + Playwright. |
| **Infraestructura `n8n`** | [`docker-compose.yml`](../../docker-compose.yml), [`infrastructure/n8n/README.md`](../../infrastructure/n8n/README.md) | Servicio `n8n:1.94.1` bajo perfil `automation` en red `web` únicamente (`127.0.0.1:5678`, sin `docker.sock`, sin acceso a red `data`). |
| **Flujos JSON `n8n`** | [`infrastructure/n8n/workflows/AUT-01..05.json`](../../infrastructure/n8n/workflows/) | 5 workflows declarativos sin secretos incrustados, con disparador cron + manual, credencial `httpHeaderAuth` y rama de incidencia (`/api/automation/incident`). |
| **Backend & BD** | [`automations.py`](../../backend/app/platform/automations.py), [`automation_routes.py`](../../backend/app/platform/automation_routes.py), [`20261201_0011_automatizaciones_n8n.py`](../../backend/alembic/versions/20261201_0011_automatizaciones_n8n.py) | Esquema `automation_workflows` / `automation_runs`, lógica pura testeable, endpoints autenticados `/api/automation/*` y `/api/admin/automations*`, bloqueo `institutional` (`403`). |
| **Scripts operativos** | [`configure.py`](../../scripts/configure.py), [`n8n-bootstrap.py`](../../scripts/n8n-bootstrap.py), [`automation-backup-sync.py`](../../scripts/automation-backup-sync.py), [`build-release.py`](../../scripts/build-release.py) | Generación idempotente de secretos en `.env`, aprovisionamiento cifrado en `n8n`, sincronización anfitriona `AUT-05` y chequeo `--check-only` de secretos en árbol Git. |
| **Interfaz Admin** | [`session.service.ts`](../../frontend/src/app/core/session.service.ts), [`workspace.component.*`](../../frontend/src/app/workspace/workspace.component.html) | Panel `#automatizaciones` con tarjetas de estado, duración, última/próxima ejecución, incidencias, alertas `AUT-04`, historial y disparo de prueba. |
| **Pruebas Fase 8** | [`test_phase8_automations_unit.py`](../../tests/test_phase8_automations_unit.py), [`test_phase8_ci_integration.py`](../../tests/test_phase8_ci_integration.py), [`test_phase8_automations.py`](../../tests/test_phase8_automations.py) | Cobertura unitaria determinista, integración CI sin Ollama y E2E local con `n8n`, reinicio de backend, aislamiento HTTPS y Playwright Chrome. |
| **Capturas reales** | [`docs/tecnologias-emergentes/assets/`](assets/) | 4 capturas PNG verificadas de UI administrativa desktop/móvil e interfaz `n8n`. |

---

## 2. Resultados finales consolidados (tras las últimas ediciones)

### A. Pruebas específicas de Fase 8 (Automatización `n8n`, CI/CD e Interfaz)

| Verificación | Evidencia / Comando | Resultado real observado |
| :--- | :--- | :--- |
| **Auditoría Git, historial y árbol rastreado** | `.local/qa-phase8/git-audit.log` + `python3 scripts/build-release.py --check-only` | `0` secretos en commits históricos; `0` secretos en archivos rastreados (`secrets_found: 0`). Etiqueta `v1.0.0-rc.1` preservada en `76d7906`. |
| **Pruebas unitarias deterministas (sin LLM/BD)** | `.local/qa-phase8/unit-final.log` (`test_phase8_automations_unit.py` + suites previas) | **`42 passed in 1.60s`** (cero fallos, cero omitidas). |
| **Validación local de pasos CI (`ci.yml`)** | `.local/qa-phase8/ci-local-validation.log` + migración en BD temporal limpia | `compileall` OK, `ruff` Fase 8 OK, Angular `tsc --noEmit` + `npm run build` OK (`npm audit`: `0 vulnerabilities`), `docker compose config --quiet` OK, `alembic upgrade head && alembic check` en BD vacía (`11` migraciones) OK y simulación `ci_integ` sin Ollama OK. |
| **Integración `n8n` + Fase 8 E2E (post-edición final UI)** | `.local/qa-phase8/phase8-e2e-final.log` (`tests/test_phase8_automations.py`) | **`2 passed in 15.73s`**: ejecución real `AUT-01`..`AUT-05` desde `n8n execute`, rama de incidencia, bloqueo RBAC estudiante `403`, aislamiento `https://localhost:4443` (`403` + `automation_enabled=false`), persistencia tras reinicio `backend` y UI Chrome admin. |
| **Coordinación híbrida de respaldo (`AUT-05`)** | `python3 scripts/automation-backup-sync.py` | Snapshot Qdrant (`2 300 416` bytes) + archivo cifrado `.ausubel-aes` verificado en entorno aislado (`host_backup_state="verified"`, `docker_socket_mounted=false`). |
| **Esquema en ambos perfiles** | `alembic check` en `demo` e `institutional` | `No new upgrade operations detected.` en ambos perfiles. |
| **Prerrequisitos integrales** | `python3 scripts/preflight.py --strict` | `ready: true`, `warnings: []`, `11/11` contenedores activos y saludables. |

### B. Regresión del sistema original (`CP-01..CP-18`, separado de Fase 8)

| Suite de regresión original | Alcance cubierto | Resultado real observado |
| :--- | :--- | :--- |
| **Regresión HTTP completa (`http://localhost:4280`)** | `test_foundation.py`, `test_phase7_security.py`, `test_phase7_stabilization.py`, `test_phase2.py`, `test_phase3.py`, `test_phase4.py`, `test_research_workflow.py`, `test_statistical_lab.py` con `AUSUBEL_TEST_DOCKER=1` | **`45 passed in 100.49s`** (cero fallos, cero omitidas; conserva `18/18` `CP-01..CP-18`). |
| **Verificación HTTPS TLS (`https://localhost:4443`)** | `test_foundation.py`, `test_phase7_security.py`, `test_statistical_lab.py` | **`17 passed in 7.57s`** (cero fallos). |
| **Navegador Chrome y accesibilidad (post-edición final UI)** | `test_browser.py`, `test_phase2_browser.py`, `test_phase3_browser.py`, `test_phase4_browser.py`, `test_research_browser.py`, `test_statistical_browser.py`, `test_phase7_accessibility.py` | **`16 passed in 114.59s`** (incluye los 4 portales desktop/móvil sin regresiones tras añadir `#automatizaciones`). |
