# Guía de Entrega Operativa (Handover) — Ausubel Edu `1.0.0-rc.1`

Este documento resume los artefactos entregados, responsabilidades de custodia, rutina operativa y procedimientos de respaldo y reversión para quienes administren o reciban Ausubel Edu en la institución.

---

## 1. Inventario del paquete candidato (`1.0.0-rc.1`)

- **Repositorio Git:** rama principal `main` limpia, con integración verificada de Angular 21 LTS (`chore/angular-21` -> `main`), migraciones Alembic hasta `20261130_0010` y pruebas automatizadas completas (`tests/`).
- **Paquete distribuible sin secretos:** generado con `scripts/build-release.py` (`make release-rc`) en `.local/release/ausubel-edu-1.0.0-rc.1.{zip,tar.gz}` junto con `MANIFEST.sha256` y `metadata.json`.
- **Manuales operativos (Markdown + PDF):** 6 guías en `docs/MANUAL_*.{md,pdf}` con capturas reales verificadas en `docs/assets/manuales/`.
- **Scripts operativos:** `scripts/preflight.py`, `scripts/configure.py`, `scripts/local-tls.sh`, `scripts/phase4-keys.py`, `scripts/protect-historical.py`, `scripts/retention.py`, `scripts/protected-backup.py`, `scripts/demo-scenarios.py`, `scripts/sustentacion.py`, `scripts/generate-manuals.py`, `scripts/build-release.py` y `Makefile`.

---

## 2. Custodia de claves, credenciales y separación de perfiles

1. **Ubicación exclusiva fuera del repositorio:** `~/.local/share/ausubel-edu/keys/`:
   - `demo-fields.key` (`0o444`) y `demo-backup.key` (`0o400`)
   - `institutional-fields.key` (`0o444`) y `institutional-backup.key` (`0o400`)
   - Respaldos en custodia de rotaciones: `~/.local/share/ausubel-edu/keys/backups/*.key.aes` (`0o400`).
2. **Regla crítica de custodia:** el archivo `institutional-backup.key` es necesario para abrir los respaldos `.ausubel-aes` institucionales; resguárdalo en un medio cifrado externo bajo control institucional, separado del equipo servidor.
3. **Nunca mezclar perfiles:** el perfil `demo` (`4280`) y el perfil `institutional` (`4443`) usan volúmenes PostgreSQL, colecciones Qdrant, claves AES y credenciales completamente separados.

---

## 3. Rutina operativa recomendada

| Frecuencia | Tarea | Comando |
|---|---|---|
| **Antes de cada sesión / defensa** | Comprobar prerrequisitos y precalentar modelos | `make check && make preheat-demo` *(o `preheat-institutional`)* |
| **Antes de sustentación académica** | Preparar entorno demo con credenciales visibles en terminal | `make sustentacion` |
| **Semanal / antes de cambios** | Respaldo cifrado consolidado + prueba de restauración aislada | `make backup-demo && make verify-demo` *(y homólogo `institutional`)* |
| **Mensual (previa revisión)** | Vista previa de retención técnica (no modifica datos) | `make retention-preview-demo` / `retention-preview-institutional` |
| **Periódica (política institucional)** | Inspección de estado y rotación versionada de clave de campos | `python3 scripts/phase4-keys.py status` / `rotate` + `rewrap` |

---

## 4. Procedimiento de reversión (Angular 21 LTS / Esquema / Datos)

- **Reversión de código Angular 21 LTS:** en el historial Git previo a la mezcla `c4f3874` (`87849c7`) se conserva íntegro Angular 20; ante cualquier regresión futura puede inspeccionarse o revertirse desde esa etiqueta base reconstruyendo únicamente `frontend` / `frontend-tls`.
- **Reversión de esquema `20261130_0010`:** antes de revertir una migración de esquema, **asegúrate de tener un respaldo consolidado verificado** o descifrar/verificar que no existan columnas `payload` dependientes sin respaldo, porque `downgrade` elimina `tutor_turns.payload`, `tutor_turns.has_check` y `tutor_turn_sources.payload`.
- **Restauración desde copia cifrada `.ausubel-aes`:** verificar primero en aislado con `protected-backup.py <perfil> verify <ruta.ausubel-aes>` antes de restaurar sobre volúmenes activos.
