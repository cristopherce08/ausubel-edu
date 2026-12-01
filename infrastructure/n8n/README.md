# Workflows n8n locales (`AUT-01` a `AUT-05`)

Los flujos exportados en esta carpeta operan exclusivamente contra el perfil `demo` de Ausubel Edu sobre la red aislada `web` (`http://backend:8000`) mediante el perfil opcional de Docker Compose `automation`.

## Controles de seguridad aplicados

- `n8n` se enlaza únicamente en `127.0.0.1:${N8N_PORT:-5678}:5678` con autenticación obligatoria de usuario local (`email/password`) y clave de cifrado `N8N_ENCRYPTION_KEY`.
- **No** se monta `/var/run/docker.sock` ni volúmenes del sistema anfitrión fuera de los JSON declarativos de solo lectura (`/opt/ausubel-workflows:ro`).
- **No** tiene conectividad a la red interna `data`, donde residen PostgreSQL y Qdrant.
- **No** almacena secretos en los JSON versionados; cada nodo HTTP referencia la credencial local `Ausubel Demo Automation Token` (`httpHeaderAuth`, header `X-Ausubel-Automation-Token`), aprovisionada en la base cifrada de `n8n` desde `.env` mediante `python3 scripts/n8n-bootstrap.py`.
- El backend rechaza explícitamente (`403`) cualquier solicitud de automatización si `APP_PROFILE != "demo"`.

## Catálogo de flujos

| Código | Archivo | Programación UTC | Endpoint FastAPI | Manejo de errores |
| :--- | :--- | :--- | :--- | :--- |
| `AUT-01` | `AUT-01-precalentamiento-ollama.json` | `0 7 * * 1-5` | `POST /api/automation/aut-01/preheat` | Rama `errorOutput` -> `POST /api/automation/incident` |
| `AUT-02` | `AUT-02-monitoreo-servicios.json` | `*/5 * * * *` | `POST /api/automation/aut-02/health-check` | Rama `errorOutput` -> `POST /api/automation/incident` |
| `AUT-03` | `AUT-03-reportes-sinteticos.json` | `0 18 * * 5` | `POST /api/automation/aut-03/synthetic-report` | Rama `errorOutput` -> `POST /api/automation/incident` |
| `AUT-04` | `AUT-04-notificacion-materiales-pendientes.json` | `0 */2 * * *` | `POST /api/automation/aut-04/pending-materials` | Rama `errorOutput` -> `POST /api/automation/incident` |
| `AUT-05` | `AUT-05-coordinacion-respaldos.json` | `30 23 * * *` | `POST /api/automation/aut-05/backup-coordinate` | Rama `errorOutput` -> `POST /api/automation/incident` |

## Arranque e importación reproducible

```bash
make start-automation
```

Para ejecutar manualmente los cinco flujos a través del motor real de `n8n`:

```bash
uv run --no-project --python 3.12 --with httpx python scripts/n8n-bootstrap.py --execute-smoke
```

Para completar en el equipo anfitrión la creación y verificación AES-256-GCM del respaldo coordinado por `AUT-05`:

```bash
make automation-backup-sync
```
