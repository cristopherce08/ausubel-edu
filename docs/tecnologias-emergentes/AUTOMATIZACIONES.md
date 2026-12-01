# Automatización de Procesos con n8n (`AUT-01` a `AUT-05`)

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*

---

## 1. Diseño de integración segura

La incorporación de `n8n` en el perfil opcional `automation` preserva intactas las responsabilidades originales del sistema: **no reemplaza** el worker documental en Python (`app/curriculum/worker.py`) ni la lógica de dominio en FastAPI. Toda acción automatizada atraviesa endpoints dedicados en [`backend/app/platform/automation_routes.py`](../../backend/app/platform/automation_routes.py) cumpliendo cuatro salvaguardas verificables:

1. **Aislamiento de red y sistema anfitrión:** el servicio `n8n` participa únicamente en la red Docker `web` (enlazado a `127.0.0.1:5678`), **carece de acceso** a la red interna `data` (`postgres`, `qdrant`), no posee credenciales de PostgreSQL y **no monta `/var/run/docker.sock`**.
2. **Autenticación doble:** el acceso a la UI de `n8n` requiere cuenta local cifrada (`ausubel-ops@ausubel.local` + `N8N_BASIC_AUTH_PASSWORD` y `N8N_ENCRYPTION_KEY`); las llamadas container-to-container hacia `http://backend:8000/api/automation/*` autentican por cabecera `X-Ausubel-Automation-Token` / `Authorization: Bearer` verificada en tiempo constante (`hmac.compare_digest`).
3. **Bloqueo de entorno institucional (`fail-closed`):** si `APP_PROFILE != "demo"`, las rutas `/api/automation/*` registran `"automation.institutional_blocked"` en `audit_events` y devuelven `403 Forbidden`. Asimismo, `automation_runs` impone `CHECK (profile = 'demo')`.
4. **Cero datos personales (PII):** ninguna respuesta o resumen en `AUT-01`..`AUT-05` expone identificadores nominales de estudiantes ni códigos personales de quien subió un archivo.

---

## 2. Catálogo detallado de flujos exportables

Los 5 archivos JSON versionados en [`infrastructure/n8n/workflows/`](../../infrastructure/n8n/workflows/) comparten una topología auditable: **Schedule Trigger** + **Manual Trigger** $\rightarrow$ **HTTP Request (`POST http://backend:8000/api/automation/...`, credencial `httpHeaderAuth`)** con dos salidas explícitas: rama normal (`NoOp`) y rama de error (`continueErrorOutput` $\rightarrow$ `POST /api/automation/incident`).

| Código | Archivo exportable | Programación UTC | Endpoint FastAPI y acción real ejecutada | Manejo de errores y auditoría |
| :---: | :--- | :--- | :--- | :--- |
| **`AUT-01`** | [`AUT-01-precalentamiento-ollama.json`](../../infrastructure/n8n/workflows/AUT-01-precalentamiento-ollama.json) | `0 7 * * 1-5` *(Lun–Vie 07:00 UTC)* | `POST /api/automation/aut-01/preheat` — Ejecuta `run_preheat()` bajo la cola controlada (`InferenceQueue`) cargando `qwen3:4b` y `bge-m3:latest` en memoria (`keep_alive=10m`). | Si el tutor está ocupado (`429`), registra `warning`; si Ollama falla (`503`), persiste `error` y dispara rama de incidencia `n8n`. Auditoría: `automation.aut01.ok` / `.busy` / `.error`. |
| **`AUT-02`** | [`AUT-02-monitoreo-servicios.json`](../../infrastructure/n8n/workflows/AUT-02-monitoreo-servicios.json) | `*/5 * * * *` *(Cada 5 minutos)* | `POST /api/automation/aut-02/health-check` — Evalúa latencia/disponibilidad de `postgres`, `qdrant`, `ollama`, `models`, cola activa del tutor y conteo de versiones documentales en error (`MaterialVersion.technical == 'error'`). | Distingue fallo crítico de infraestructura (`error`) de incidencias técnicas en biblioteca (`warning`). Auditoría: `automation.aut02.ok` / `.warning` / `.incident`. |
| **`AUT-03`** | [`AUT-03-reportes-sinteticos.json`](../../infrastructure/n8n/workflows/AUT-03-reportes-sinteticos.json) | `0 18 * * 5` *(Viernes 18:00 UTC)* | `POST /api/automation/aut-03/synthetic-report` — Busca el último `StatisticalRun` en `demo` cuyo `Study.synthetic == True` esté cerrado/archivado, verifica `dataset_sha256`, construye un digest JSON agregado sin PII y lo guarda en `/app/storage/automation-reports/`. | Si no existen cohortes sintéticas cerradas, registra `warning` (`skipped`); si falla la huella SHA-256 responde `503` con alerta. Auditoría: `automation.aut03.ok` / `.skipped` / `.error`. |
| **`AUT-04`** | [`AUT-04-notificacion-materiales-pendientes.json`](../../infrastructure/n8n/workflows/AUT-04-notificacion-materiales-pendientes.json) | `0 */2 * * *` *(Cada 2 horas)* | `POST /api/automation/aut-04/pending-materials` — Consulta `MaterialVersion.approval == 'pending'` y errores técnicos (`error`) proyectando únicamente título, procedencia, número de versión y fecha (sin `uploaded_by`), publicando notificación interna en el panel admin. | Señala `warning` si existen fallos técnicos de indexación pendientes junto a las aprobaciones. Auditoría: `automation.aut04.ok`. |
| **`AUT-05`** | [`AUT-05-coordinacion-respaldos.json`](../../infrastructure/n8n/workflows/AUT-05-coordinacion-respaldos.json) | `30 23 * * *` *(Diario 23:30 UTC)* | `POST /api/automation/aut-05/backup-coordinate` — Comprueba salud de PostgreSQL/Qdrant, valida que no existan trabajos documentales en curso, genera una instantánea puntual en Qdrant (`POST /collections/{name}/snapshots`) y emite un ticket `coordination_id`. | El equipo anfitrión consume la coordinación con `make automation-backup-sync` ([`automation-backup-sync.py`](../../scripts/automation-backup-sync.py)), cifra el paquete `.ausubel-aes`, lo verifica en contenedores aislados y confirma SHA-256 en `/api/automation/aut-05/confirm`. |

---

## 3. Evidencia de ejecución en motor real de `n8n`

Las cinco automatizaciones fueron aprovisionadas mediante `scripts/n8n-bootstrap.py` y ejecutadas directamente desde `ausubel-edu-n8n-1` (`n8n execute`), verificando en PostgreSQL (`automation_runs`) los registros reales junto con las pruebas desde API, panel administrativo y coordinación completa `AUT-05`:

| Ejecución observada | Origen registrado | Estado obtenido | Duración (ms) | Detalle / Incidencia real |
| :--- | :--- | :---: | :---: | :--- |
| **`AUT-01`** (`execution_id=1`) | `n8n_manual` | `success` | `83 ms` | Modelos `qwen3:4b` y `bge-m3:latest` confirmados en memoria (`warm`). |
| **`AUT-02`** (`execution_id=2`) | `n8n_manual` | `warning` | `10 ms` | Detectó correctamente `11 versión(es) de material curricular en error técnico` históricas en biblioteca. |
| **`AUT-03`** (`execution_id=3`) | `n8n_manual` | `success` | `6 ms` | Validó `dataset_sha256` y emitió `aut03-synthetic-*.json` con huella `report_sha256`. |
| **`AUT-04`** (`execution_id=4`) | `n8n_manual` | `warning` | `1 ms` | Reportó `12` materiales pendientes de aprobación docente y `11` errores técnicos sin exponer PII. |
| **`AUT-05`** (`execution_id=5` + host sync) | `n8n_manual` / `test` | `success` | `71 ms` / `82 ms` | Snapshot Qdrant `ausubel_demo_8cd25035b1f6e94e` (`2 300 416` bytes) + archivo cifrado `20261201-044523-4882ac8b.ausubel-aes` verificado en entorno aislado (`docker_socket_mounted=false`). |
| **`AUT-02`** (disparo en interfaz Angular) | `admin_manual` | `warning` | `15 ms` | Ejecutado desde botón `Probar AUT-02` en `#automatizaciones`. |
