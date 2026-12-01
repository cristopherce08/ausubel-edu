# Informe Técnico — Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps

**Asignatura:** Tecnologías Emergentes  
**Repositorio:** `ausubel-edu` · Rama `feature/tecnologias-emergentes` *(preserva etiqueta base `v1.0.0-rc.1` en `76d7906`)*

---

## 1. Introducción y planteamiento del problema

La integración de modelos de lenguaje en educación secundaria enfrenta habitualmente tres problemáticas críticas cuando pasa de prototipos experimentales a plataformas operativas:

1. **Dependencia de APIs externas y exposición de datos:** delegar interacciones de estudiantes a servicios en la nube introduce costos variables, latencia impredecible ante fallos de red y riesgos de transferencia de datos académicos o evaluativos sensibles fuera del recinto institucional.
2. **Sobrecarga operativa y falta de automatización:** las tareas recurrentes necesarias para sostener un servicio de IA local confiable —como precalentar modelos antes de clase, monitorear bases vectoriales y relacionales, revisar colas de materiales docentes pendientes, consolidar reportes analíticos y coordinar respaldos cifrados— suelen quedar sujetas a ejecución manual propensa a omisiones.
3. **Ausencia de disciplina DevOps reproducible:** sin separación de entornos, análisis estático automatizado, validación limpia de migraciones ni verificación reproducible de contenedores, las evoluciones rápidas rompen flujos existentes y dificultan la auditoría técnica.

Ausubel Edu contaba previamente (en `v1.0.0-rc.1`, fases 1 a 7) con una base local completa construida con Angular 21 LTS, FastAPI, PostgreSQL 17, Qdrant v1.15.5 y Ollama nativo (`qwen3:4b` y `bge-m3:latest`), orientada al aprendizaje autorregulado y validación científica en entorno controlado. El problema de esta adaptación consiste en integrar **automatización de procesos con `n8n`**, **pipelines CI/CD reproducibles** y **documentación/gobernanza formal de Prompt Engineering y RAG**, sin degradar el aislamiento institucional, sin exponer credenciales en el código fuente y sin alterar la metodología de investigación original.

---

## 2. Objetivos

### Objetivo general
Diseñar e implementar la adaptación de **Ausubel Edu** como plataforma educativa inteligente reproducible y observable mediante la integración articulada de **IA generativa local (RAG + Prompt Engineering)**, **automatización de procesos con `n8n`** y **prácticas DevOps/CI/CD**, manteniendo ejecución local y seguridad estricta de datos.

### Objetivos específicos
1. **Incorporar `n8n` de forma aislada y segura** en Docker Compose mediante el perfil opcional `automation`, implementando y exportando cinco flujos operativos (`AUT-01` a `AUT-05`) autenticados vía endpoints específicos de FastAPI sin acceso directo a PostgreSQL ni montaje de `docker.sock`.
2. **Ampliar discretamente el portal administrativo Angular** para visualizar ejecuciones reales persistidas en PostgreSQL (disponibilidad, estado, duración, última y próxima ejecución, incidencias e historial) manteniendo intacta la identidad visual del sistema.
3. **Establecer pipelines CI/CD en `.github/workflows/`** que verifiquen automáticamente compilación Angular, análisis estático, dependencias, migraciones Alembic, pruebas unitarias/integración sin LLM y construcción Docker, diferenciando explícitamente lo ejecutable en runners cloud frente al runner local Apple Silicon para Ollama.
4. **Formalizar la arquitectura de IA generativa y Prompt Engineering**, documentando prompts versionados, pistas graduadas, recuperación Qdrant, validación estructurada de citas y el registro transparente de la discrepancia de rúbrica respecto a APIs de OpenAI.
5. **Validar la estabilidad funcional y de seguridad sin regresiones**, comprobando `AUT-01`..`AUT-05` junto con la regresión integral `CP-01`..`CP-18`, el aislamiento del perfil `institutional` y la ausencia total de secretos en el historial Git.

---

## 3. Tecnologías seleccionadas y justificación

| Eje tecnológico | Tecnología elegida | Justificación técnica en Ausubel Edu |
| :--- | :--- | :--- |
| **Automatización de procesos** | **`n8n` (`1.94.1`, Docker)** + endpoints acotados **FastAPI** | Permite modelar disparadores cron y manuales, credenciales cifradas por `N8N_ENCRYPTION_KEY`, manejo explícito de errores (`errorOutput`) y exportación declarativa en JSON (`AUT-01`..`AUT-05`) sin introducir accesos privilegiados al anfitrión. |
| **DevOps, CI/CD y contenedores** | **Docker Compose** (perfiles `demo`, `institutional`, `automation`), **GitHub Actions**, **Ruff**, **Alembic**, `npm audit` | Aísla redes (`web` vs `data internal`), automatiza compilación Angular (`Node 24`), validación de esquema relacional sobre `postgres:17-alpine` + `qdrant:v1.15.5`, análisis estático e higiene criptográfica antes de cualquier publicación. |
| **IA generativa y RAG** | **Ollama nativo (`qwen3:4b`, `bge-m3:latest`)** + **Qdrant v1.15.5** + **Pydantic JSON Schema** | Habilita aceleración unificada en Apple Silicon (`Metal GPU`), privacidad integral de datos en local, embeddings multilingües de `1024` dimensiones (`bge-m3`) y generación estructurada estricta (`GroundedDraft`) verificable contra fragmentos aprobados. |
| **Capa aplicativa y seguridad** | **FastAPI 0.165 / SQLAlchemy 2.0 / PostgreSQL 17 / Angular 21 LTS / Argon2id + AES-256-GCM** | Reutiliza íntegramente el núcleo sólido de fases 1–7, añadiendo persistencia de auditoría y ejecuciones (`20261201_0011`) sin duplicar lógica ni debilitar permisos RBAC ni TLS. |

*(Nota sobre rúbrica)*: La rúbrica del curso cita APIs de OpenAI; el mantenimiento exclusivo de Ollama local se justifica por privacidad de datos escolares y operación local sin servicios externos, dejando **pendiente de confirmación docente** la aceptación oficial de este proveedor.

---

## 4. Arquitectura

La plataforma opera sobre una topología de dos redes Docker y tres perfiles Compose (`demo` en `http://127.0.0.1:4280`, `institutional` en `https://127.0.0.1:4443` y `automation` en `http://127.0.0.1:5678`). El diagrama completo y las tablas de puertos, redes y migraciones constan en [`ARQUITECTURA.md`](ARQUITECTURA.md).

Puntos arquitectónicos clave de la adaptación:
- **Contención de red:** `postgres` y `qdrant` pertenecen solo a `data` (`internal: true`). `n8n` pertenece solo a `web` y únicamente invoca `http://backend:8000/api/automation/*`.
- **Aislamiento de perfil:** las rutas de automatización rechazan (`403`) cualquier solicitud cuando `APP_PROFILE != "demo"`, y la tabla `automation_runs` impone `CHECK (profile = 'demo')`.
- **Cero `docker.sock` en contenedores:** en `AUT-05`, FastAPI coordina precondiciones y genera instantáneas dentro de Qdrant sobre la red `data`, mientras que el empaquetado cifrado AES-256-GCM (`.ausubel-aes`) se completa desde el equipo anfitrión mediante `scripts/automation-backup-sync.py` usando claves custodiadas en `~/.local/share/ausubel-edu/keys/`.

---

## 5. Desarrollo de componentes

Los nuevos artefactos desarrollados sobre la rama `feature/tecnologias-emergentes` se detallan a continuación:

- **Modelo y lógica pura de automatizaciones ([`backend/app/platform/automations.py`](../../backend/app/platform/automations.py)):** define el catálogo `WORKFLOW_CATALOG`, modelos ORM `AutomationWorkflow` y `AutomationRun`, verificación de tokens en tiempo constante (`verify_automation_token`), cálculo de próximas ejecuciones UTC (`compute_next_run_at`), redacción segura de incidencias (`redact_incident`), resúmenes sintéticos libres de PII (`build_synthetic_digest`) y notificaciones curriculares sin códigos personales (`format_pending_materials_notification`).
- **Migración de esquema ([`20261201_0011_automatizaciones_n8n.py`](../../backend/alembic/versions/20261201_0011_automatizaciones_n8n.py)):** crea `automation_workflows` (con siembra inicial de `AUT-01`..`AUT-05`) y `automation_runs`, registrada también en [`backend/alembic/env.py`](../../backend/alembic/env.py) para asegurar `alembic check` limpio.
- **API de automatización y panel administrativo ([`backend/app/platform/automation_routes.py`](../../backend/app/platform/automation_routes.py)):** expone `GET /api/automation/catalog`, `POST /api/automation/aut-01/preheat`..`aut-05/backup-coordinate`, `POST /api/automation/aut-05/confirm` y `POST /api/automation/incident` para `n8n`, además de `GET /api/admin/automations` y `POST /api/admin/automations/{code}/trigger` protegidos con cookie + RBAC `services:read` + validación de origen (`check_origin`) para el administrador.
- **Configuración y scripts operativos:** actualización idempotente en [`scripts/configure.py`](../../scripts/configure.py) y [`.env.example`](../../.env.example), extensión de detección de secretos (`--check-only`) en [`scripts/build-release.py`](../../scripts/build-release.py), inicialización automatizada de usuario/credencial/flujos `n8n` en [`scripts/n8n-bootstrap.py`](../../scripts/n8n-bootstrap.py) y sincronizador anfitrión de respaldos en [`scripts/automation-backup-sync.py`](../../scripts/automation-backup-sync.py).
- **Portal administrativo Angular ([`session.service.ts`](../../frontend/src/app/core/session.service.ts), [`workspace.component.*`](../../frontend/src/app/workspace/workspace.component.html)):** añade la sección `#automatizaciones` y el enlace de navegación lateral conservando exactamente los tokens SCSS (`--paper`, `--primary`, `--mist`, `Newsreader`, `Figtree`), diseño responsivo (`0 px` overflow en escritorio y móvil) y prueba manual por flujo.

---

## 6. Automatización de procesos

Se implementaron cinco flujos exportables en JSON en [`infrastructure/n8n/workflows/`](../../infrastructure/n8n/workflows/) (documentación detallada en [`AUTOMATIZACIONES.md`](AUTOMATIZACIONES.md)):

1. **`AUT-01` (`0 7 * * 1-5`):** Precalentamiento programado de Ollama (`qwen3:4b` y `bge-m3:latest`) vía `run_preheat()` bajo `InferenceQueue`, registrando carga en memoria y manejando contención `429` o indisponibilidad `503`.
2. **`AUT-02` (`*/5 * * * *`):** Monitoreo de disponibilidad de `postgres`, `qdrant`, `ollama`, `models`, cola de inferencia y versiones curriculares en estado técnico `error`.
3. **`AUT-03` (`0 18 * * 5`):** Generación automatizada de digest estadístico en JSON verificando huella `dataset_sha256` exclusivamente sobre `Study.synthetic == True` en estado cerrado/archivado.
4. **`AUT-04` (`0 */2 * * *`):** Detección y notificación interna de versiones de materiales curriculares pendientes de aprobación docente o con fallo técnico sin exponer datos de usuarios.
5. **`AUT-05` (`30 23 * * *`):** Coordinación segura de respaldos: verificación previa de servicios/trabajos y snapshot Qdrant vía FastAPI, complementada en anfitrión por `make automation-backup-sync` para cifrado `.ausubel-aes` y confirmación verificada de hash SHA-256.

---

## 7. Pipeline CI/CD

La configuración de integración continua en [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) y [`.github/workflows/local-ollama-e2e.yml`](../../.github/workflows/local-ollama-e2e.yml) (documentada en [`DEVOPS.md`](DEVOPS.md)) ejecuta validaciones diferenciadas:
- **`ci.yml` (runner estándar sin LLM):** compilación bytecode Python, análisis estático con Ruff, auditoría de secretos en archivos rastreados (`scripts/build-release.py --check-only`), verificación JSON de los 5 flujos `n8n`, `npm audit --omit=dev`, `tsc --noEmit` y `npm run build` de Angular 21 con artefacto `frontend-dist`, suite unitaria en Python sin LLM/BD, migraciones `alembic upgrade head && alembic check` + pruebas de integración contra contenedores `postgres:17-alpine` y `qdrant:v1.15.5`, y construcción de imágenes Docker.
- **`local-ollama-e2e.yml` (`workflow_dispatch` sobre runner local Apple Silicon):** orquesta `preflight.py --strict`, arranque `start-automation`, ejecución real de `n8n` + Ollama y pruebas Playwright/regresión completa sin simular en la nube resultados dependientes de GPU local.

---

## 8. Inteligencia artificial generativa

La capa de IA generativa y su documentación completa en [`PROMPT_ENGINEERING.md`](PROMPT_ENGINEERING.md) mantienen:
- **Embeddings y búsqueda semántica:** `bge-m3:latest` (`1024` dimensiones) + Qdrant con umbral mínimo coseno `0.47`, doble verificación de autorización en PostgreSQL y caché LRU en caliente (`128` entradas).
- **Prompt Engineering versionado por SHA-256:** evolución documentada `ausubel-1` $\rightarrow$ `ausubel-2` $\rightarrow$ `ausubel-3` (reducción de rechazos falsos ante pertinencia parcial), taxonomía socrática de 4 niveles (`question`, `concept_hint`/`intermediate_hint`, `decomposition`, `verification`) + `activation`, `feedback` y `metacognition`.
- **Confiabilidad y seguridad de salida:** contrato JSON forzado `GroundedDraft`, compuerta `output_gate` contra citas inválidas, PII, URLs o solución directa, aislamiento de campos `*_no_confiable`, filtrado de 6 categorías de riesgo (`policy.py`) y hasta 1 reintento acotado (`<= 6 s`) sin historial previo.

---

## 9. Resultados esperados y reales

Los valores reportados a continuación corresponden exclusivamente a ejecuciones observadas y registradas tras el cierre de implementación en la rama `feature/tecnologias-emergentes` (detalle en [`EVIDENCIAS.md`](EVIDENCIAS.md)):

| Área evaluada | Resultado esperado | Resultado real observado tras cambios |
| :--- | :--- | :--- |
| **Auditoría Git y secretos** | `0` secretos, `.env`, claves o respaldos en árbol/historial; `v1.0.0-rc.1` intacto. | `275` archivos rastreados verificados, `0` secretos detectados (`scripts/build-release.py --check-only`); etiqueta `v1.0.0-rc.1` intacta en `76d7906`. |
| **Automatizaciones `AUT-01`..`AUT-05` en `n8n`** | Ejecución real autenticada, manejo de incidencias, historial persistente y `0` PII. | `5/5` flujos activos ejecutados por `n8n execute` y panel admin (`tests/test_phase8_automations.py`); persistencia confirmada tras reiniciar `backend`; `AUT-05` sincronizó snapshot Qdrant (`2 300 416` B) y archivo `.ausubel-aes` verificado en anfitrión. |
| **Aislamiento perfil `institutional`** | Bloqueo `403` de automatizaciones en HTTPS `4443`. | Confirmado vía HTTPX sobre `https://localhost:4443`: `POST /api/automation/*` $\rightarrow$ `403`, `/api/admin/automations` retorna `automation_enabled: false`. |
| **Validaciones locales CI/CD** | Compilación Angular, Ruff, migraciones limpias, unitarias y Docker exitosos. | Angular `tsc` + `ng build` OK (`0 vulnerabilities`), `42/42` unitarias sin LLM/BD (`tests/test_phase8_automations_unit.py` + fases previas), `alembic upgrade head && alembic check` en BD limpia OK (`11` migraciones), simulación `ci_integ` con Ollama offline `503`/`error` honesto OK. |
| **Interfaz y accesibilidad** | Sección `#automatizaciones` integrada con `0 px` desbordamiento desktop y móvil. | Escritorio `1440×900`: `overflow = 0 px`, `5` tarjetas y tabla historial visible; Móvil `390×844`: `overflow = 0 px`. |
| **Regresión original del sistema** | Conservación integral de `CP-01..CP-18` y módulos científicos sin regresiones. | **HTTP (`http://localhost:4280`):** `45 passed in 100.49s` (`18/18` `CP-01..CP-18`); **HTTPS (`https://localhost:4443`):** `17 passed in 7.57s` (`foundation`, `security`, `statistical_lab`); **Navegador Chrome + Accesibilidad:** `16 passed in 114.59s`; **Fase 8 post-edición UI:** `2 passed in 15.73s` + `42 passed in 1.60s` unitarias; `alembic check` limpio en ambos perfiles. |

---

## 10. Capturas reales

### Panel administrativo de automatizaciones (Escritorio `1440×900` y Móvil `390×844`)

![Panel administrativo de automatizaciones en escritorio](assets/admin-automatizaciones-desktop.png)

![Panel administrativo de automatizaciones en vista móvil](assets/admin-automatizaciones-mobile.png)

### Instancia local de `n8n` y flujo `AUT-02` con manejo de errores

![Lista de cinco workflows activos en n8n local](assets/n8n-workflows-list.png)

![Lienzo de flujo AUT-02 en n8n con salidas de éxito y error](assets/n8n-aut02-canvas.png)

---

## 11. Limitaciones

1. **Confirmación pendiente de proveedor LLM:** la rúbrica menciona APIs de OpenAI; se mantiene **Ollama** (`qwen3:4b`) local por privacidad y control de costos, requiriendo aprobación explícita del docente.
2. **Validación en runner Apple Silicon vs GitHub Cloud:** los flujos de GitHub Actions que no requieren LLM pueden ejecutarse en `ubuntu-latest`, pero las pruebas con `qwen3:4b`/`bge-m3` solo se ejecutan de verdad en estación Apple Silicon (`local-ollama-e2e.yml`), no existiendo aún un repositorio remoto configurado ni runner cloud con GPU para el proyecto.
3. **Condicionantes heredadas de inferencia y concurrencia (`KNOWN_LIMITATIONS.md`):** en frío (`cold_1`: `3337 ms`) y en ráfagas simultáneas de 4 o más alumnos (`c=4`: `3164,8 ms`; `c=8`: `5531,2 ms`; `c=10`: `2` rechazos `429`), la respuesta excede el objetivo ideal de `3,0 s`; asimismo un modelo 4B conserva naturaleza estocástica ante consultas muy ambiguas sin relajar validaciones.
4. **Uso exclusivamente demostrativo (`institutional_validated = false`):** el acceso con participantes menores reales y cohortes escolares reales continúa bloqueado por diseño hasta cumplir las exigencias éticas, consentimientos y validación docente presencial.
5. **Alcance híbrido de `AUT-05` en respaldo completo:** por seguridad (ausencia deliberada de `docker.sock` en contenedores), `n8n` prepara la instantánea Qdrant y el ticket de coordinación en FastAPI, requiriendo el ejecutor anfitrión `make automation-backup-sync` para cifrar el archivo `.ausubel-aes` final con las llaves custodiadas en el sistema anfitrión.

---

## 12. Conclusiones

La adaptación desarrollada demuestra que es técnicamente viable integrar **automatización operativa (`n8n`)**, **pipelines CI/CD reproducibles (GitHub Actions + Docker Compose)** e **inteligencia artificial generativa local (RAG + Prompt Engineering versionado)** sobre una plataforma educativa ya estructurada, sin comprometer la privacidad de datos ni destruir su base arquitectónica previa (`v1.0.0-rc.1`).

En particular, el patrón **Zero-Trust aplicado a `n8n`** —aíslamiento de red `web`, ausencia total de `docker.sock`, prohibición de acceso directo a PostgreSQL, token de ámbito limitado y bloqueo estricto ante el perfil `institutional`— permite aprovechar orquestadores visuales de automatización sin abrir vectores de escalamiento de privilegios ni filtrar información sensible. Con ello, Ausubel Edu queda consolidado tanto para sustentación académica como para revisión técnica integral en la asignatura Tecnologías Emergentes.
