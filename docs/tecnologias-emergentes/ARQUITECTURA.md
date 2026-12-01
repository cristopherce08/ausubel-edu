# Arquitectura del Sistema — Adaptación Tecnologías Emergentes

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*

---

## 1. Visión general y topología de redes

Ausubel Edu mantiene una arquitectura modular **100 % local-first** basada en contenedores Docker Compose con aislamiento explícito en dos redes (`web` y `data` con `internal: true`), evitando que capas periféricas (proxy Nginx y orquestador `n8n`) alcancen directamente las bases de datos relacional y vectorial.

```mermaid
flowchart LR
    OP["Operador / Admin (127.0.0.1:4280 / :4443 / :5678)"] -->|"HTTP / HTTPS TLS"| NG["Nginx (frontend / frontend-tls)"]
    OP -->|"Auth email + contraseña local"| N8N["n8n 1.94.1 (perfil automation, red web)"]
    NG -->|"/api/*"| BE["FastAPI Backend (:8000, redes web + data)"]
    N8N -->|"POST /api/automation/* + X-Ausubel-Automation-Token"| BE
    BE <-->|"SQLAlchemy + Psycopg 3 (AES-256-GCM en campos sensibles)"| PG["PostgreSQL 17 (red interna data)"]
    BE <-->|"HTTP interno + Qdrant Snapshots"| QD["Qdrant v1.15.5 (red interna data)"]
    WK["Worker Documental (redes web + data)"] <--> PG
    WK <--> QD
    BE -->|"host.docker.internal:11434 (Ollama nativo M4 Pro)"| OL["Ollama: qwen3:4b + bge-m3:latest"]
    WK -->|"Embeddings BGE-M3"| OL
    HOST["Scripts Anfitrión (protected-backup.py / automation-backup-sync.py)"] -->|"Clave solo anfitrión (~/.local/share/ausubel-edu/keys)"| HS["Almacén .ausubel-aes (.local/backups)"]
    HOST -.->|"Confirma SHA-256 AUT-05 vía /api/automation/aut-05/confirm"| BE
```

---

## 2. Separación estricta de perfiles e interfaces

| Componente | Perfil `demo` (`4280`) | Perfil `institutional` (`4443`) | Perfil `automation` (`5678`) | Restricciones de seguridad |
| :--- | :---: | :---: | :---: | :--- |
| **PostgreSQL 17 + Qdrant v1.15.5** | Activo (red `data` interna) | Instancia separada (`ausubel-institutional`) | No accesible directamente | Puertos `5432` y `6333` cerrados al anfitrión en Compose. |
| **Backend FastAPI (`0.6.0`)** | `APP_PROFILE=demo` | `APP_PROFILE=institutional`, TLS + cookies `__Host-` | Recibe solicitudes sobre red `web` | Rechaza automatizaciones (`403`) y muestra `automation_enabled=false` en `institutional`. |
| **Worker Documental** | Extracción DOCX/PDF/TXT + indexación | Instancia aislada | Monitoreado indirectamente (`AUT-02`) | Volumen `curriculum_data` montado `:ro` en worker; heartbeat cada `< 150s`. |
| **Frontend Angular 21 LTS + Nginx** | `http://localhost:4280` | `https://localhost:4443` (CSP, HSTS, TLS) | Consume `/api/admin/automations` autenticado | Cero CDN externos; fuentes locales `Figtree` y `Newsreader`. |
| **n8n (`1.94.1`)** | Se acopla al backend `demo` | **Bloqueado / Incompatible por diseño** | `127.0.0.1:5678:5678` | **Sin `docker.sock`**, sin acceso a red `data`, sin claves de respaldo ni datos PII. |

---

## 3. Modelo de datos incorporado en Fase 8 (`20261201_0011`)

Además de las migraciones `20261129_0001`..`20261130_0010`, la migración [`20261201_0011_automatizaciones_n8n.py`](../../backend/alembic/versions/20261201_0011_automatizaciones_n8n.py) crea dos tablas dedicadas y siembra el catálogo inicial:

1. `automation_workflows`: catálogo de flujos (`code` PK `AUT-01`..`AUT-05`, `name`, `description`, `endpoint_path`, `schedule_cron`, `schedule_label`, `enabled`, `next_run_at`).
2. `automation_runs`: historial real de ejecuciones (`id`, `workflow_code` FK, `profile`, `trigger_source`, `status`, `started_at`, `finished_at`, `duration_ms`, `incident`, `summary` JSONB, `next_run_at`, `external_execution_id`, `audit_event_id` FK -> `audit_events.id`) con `CheckConstraint("profile = 'demo'")` para hacer cumplir incluso a nivel de esquema que ninguna corrida de automatización contamine datos reales o institucionales.

---

## 4. Frontera de privacidad y cifrado en el flujo de datos

- **Cifrado de campos (`study/private.py`):** se mantiene AES-256-GCM con anillo versionado en clave externa `/run/secrets/ausubel-fields`.
- **`AUT-03` (Reportes sintéticos):** antes de resumir métricas estadísticas, consulta únicamente `Study.synthetic == True` y `Cohort.kind == 'demo'`, verifica la huella SHA-256 del snapshot congelado (`StatisticalRun.dataset_sha256`), descifra únicamente resultados agregados en memoria y persiste un digest JSON sin identificadores personales (`report_sha256`).
- **`AUT-04` (Materiales pendientes):** proyecta exclusivamente `material_id`, `version_id`, `title`, `provenance`, `version`, `technical` y `uploaded_at`, omitiendo deliberadamente `uploaded_by` o códigos de cuenta.
- **`AUT-05` (Respaldos):** `n8n` nunca invoca comandos Docker; solicita a FastAPI verificación de servicios/trabajos y snapshot de colecciones Qdrant sobre la red `data`, mientras la generación y cifrado del archivo `.ausubel-aes` permanece bajo custodia exclusiva del equipo anfitrión mediante `scripts/protected-backup.py` y `scripts/automation-backup-sync.py`.
