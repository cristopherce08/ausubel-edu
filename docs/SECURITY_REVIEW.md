# Revisión Integral de Seguridad y Protección de Datos (`1.0.0-rc.1`)

Este informe documenta la auditoría sistemática de seguridad ejecutada en la Fase 7 sobre los entornos locales autorizados `demo` (`http://localhost:4280`) e `institutional` (`https://localhost:4443`), así como las mejoras implementadas en protección de datos históricos, gestión versionada de claves, retención técnica y respaldos verificables.

---

## 1. Alcance y metodología

Todas las comprobaciones se realizaron exclusivamente en el entorno local del repositorio mediante pruebas automatizadas (`tests/test_phase7_security.py`, `tests/test_phase7_crypto_unit.py`, `tests/test_phase7_retention_unit.py`, `tests/test_foundation.py`), auditoría de dependencias (`npm audit --omit=dev` y `pip list`) e inspección directa de contenedores, cabeceras HTTP/HTTPS y base de datos. **No se realizaron pruebas contra sistemas externos.**

---

## 2. Resultados de la auditoría por dominio

| Área | Controles verificados | Estado |
|---|---|---|
| **Autenticación y contraseñas** | Hash `Argon2id` en todas las cuentas (`user_accounts`), límite mínimo de 16 caracteres en cuentas gestionadas/restablecimiento, bloqueo contra tasas excesivas (`LoginThrottle` ventana global 60/min y por código 8/5 min), sin eco de secretos en errores ni logs. | Verificado |
| **Sesiones y revocación** | Token aleatorio en cookie `HttpOnly`, `SameSite=Strict`, `Path=/`, `Secure=True` en perfil institucional (`https://localhost:4443`), almacenamiento de hash SHA-256 en PostgreSQL (`auth_sessions`), revocación inmediata al cerrar sesión, desactivar cuenta, cambiar rol o restablecer contraseña. | Verificado |
| **CSRF y cabeceras HTTP/TLS** | Validación estricta de `Origin` (`check_origin`, rechazo `403` ante origen externo) en mutaciones; Nginx con `server_tokens off`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `Content-Security-Policy` restrictiva (`frame-ancestors 'none'; object-src 'none'`), `Cache-Control: no-store` en API/descargas, TLS local RSA-3072 (`localhost.crt`). *(HSTS omitido deliberadamente en `localhost` para no bloquear el perfil HTTP demo `:4280` en el mismo host).* | Verificado |
| **Autorización y aislamiento de recursos** | RBAC estricto (`student`, `teacher`, `researcher`, `admin`); aislamiento de sesiones/turnos entre estudiantes (`404`), entre secciones/docentes (`404`), entre estudios/cohortes/investigadores sin concesión `StudyAccess` (`404`), separación criptográfica de perfiles (`demo` vs. `institutional`) y bloqueo institucional para cohortes reales (`403`). | Verificado |
| **Protección documental y consultas BD** | Validación de firmas `%PDF-`/`%%EOF` y ZIP DOCX, inspección del grafo PDF ante `/JS`/`/JavaScript`/`/Launch`/`/OpenAction`/`/AA`/`/EmbeddedFiles`/`/XFA`/`/RichMedia`, bloqueo `422` de macros/XXE/patrones activos, nombres saneados sin ruta relativa, descarga autenticada por curso; ORM SQLAlchemy 2.0 parametrizado y locks explícitos sin SQL concatenado del usuario. | Verificado |
| **Dependencias y Docker** | `npm audit --omit=dev` en Angular 21 LTS (`0 vulnerabilities`); imágenes Python `3.12-slim` ejecutándose con usuario sin privilegios (`ausubel`), PostgreSQL `5432` y Qdrant `6333` sin puertos publicados en `127.0.0.1` (`connect_ex != 0`). | Verificado |

---

## 3. Inventario y clasificación de datos + cobertura AES-256-GCM

| Categoría | Tablas / Campos | Estado de cifrado | Justificación / Observación |
|---|---|---|---|
| **Configuración pública y académica** | `roles`, `permissions`, `academic_periods`, `education_levels`, `grades`, `sections`, `subjects`, `grade_subjects`, `course_offerings`, `units`, `topics`, `tutor_prompt_versions` | En claro | Datos estructurales y catálogos sin información personal ni narrativa sensible; necesarios para consultas relacionales y RBAC. |
| **Cuentas seudonimizadas y sesiones** | `user_accounts`, `auth_sessions`, `login_throttles`, `enrollments`, `teaching_assignments` | Hash `Argon2id` / `SHA-256` | Códigos ficticios (`EST-*`, `DOC-*`, `INV-*`, `ADM-*`), sin nombres reales ni correos electrónicos. |
| **Textos de autorreflexión** | `study_reflections.payload` | **AES-256-GCM** | Cifrado por campo con AAD vinculado a perfil, propósito y `session_id`. |
| **Observaciones e incidencias docentes** | `learning_teacher_note_revisions.payload`, `learning_protocol_incidents.payload`, `intervention_attendance_reviews.payload` | **AES-256-GCM** | Cifrado autenticado con historial por revisión e identificador de recurso. |
| **Conversaciones con el tutor (Nuevo Fase 7)** | `tutor_turns.payload`, `tutor_turn_sources.payload` | **AES-256-GCM** (`AK2`) | Migración Alembic `20261130_0010` + migración verificada `app/tutor/protection.py` (534 turnos y 292 fuentes en `demo`; 143 turnos y 16 fuentes en `institutional` verificados ida y vuelta antes de limpiar texto en claro; `has_check` booleano conserva comprobaciones sin exponer pregunta). |
| **Datos científicos e instrumentos** | `research_authorizations.evidence`, `research_expert_reviews.payload`, `research_responses.{payload,grade}`, `research_application_incidents.note`, `research_statistical_runs.{snapshot,result,engine_source,report}`, `research_statistical_reviews.evidence` | **AES-256-GCM** | Protección autenticada integral de respuestas, puntajes, dictámenes, instantáneas congeladas e informes PDF. |
| **Planificación e historial resumido** | `study_goals`, `study_subgoals`, `goal_revisions.snapshot`, `learning_summaries.facts` | En claro (seudonimizado) | Vinculado solo a códigos `EST-*` para filtrar calendarios, temporizadores y alertas por meta en servidor; protegido por aislamiento de propietario y cifrado de disco/respaldo. |
| **Archivos documentales y Qdrant** | `materials`, `material_versions.paragraphs`, `material_fragments.content`, `/app/storage/*`, colecciones Qdrant `ausubel_*` | En claro por diseño operativo | Contenido curricular no personal requerido para extracción de texto, citas verificables `[n]` y búsqueda vectorial coseno (`BGE-M3`). Reside tras descarga autenticada y almacenamiento cifrado en host (`FileVault`). |
| **Registros técnicos y auditoría** | `audit_events`, `learning_events`, `learning_alerts`, `tutor_generation_metrics`, `retrieval_metrics`, `research_events`, `research_technical_records` | En claro (metadatos sin PII) | Telemetría operativa sin texto libre confidencial ni credenciales. |

---

## 4. Gestión versionada de claves (`scripts/phase4-keys.py`)

- Almacenamiento fuera del repositorio en `~/.local/share/ausubel-edu/keys/` (`0o700`), con claves por perfil (`demo-fields.key` `0o444`, `demo-backup.key` `0o400`, `institutional-fields.key` `0o444`, `institutional-backup.key` `0o400`). `.gitignore` excluye `.local/` y `.env.*`.
- El módulo `backend/app/study/private.py` lee anillos versionados (`v1` de 32 bytes crudos bajo ID `k1` y `v2` JSON con clave activa `active` + múltiples claves históricas `k1, k2, k3...`).
- **Compatibilidad retroactiva:** los registros legados `v1` siguen descifrándose transparentemente mediante AAD `ausubel:fields:v1:...` y clave `k1`; toda nueva escritura o re-envoltura usa cabecera `AK2\x00` con ID de clave explícito y AAD `ausubel:fields:v2:{profile}:{key_id}:{purpose}:{resource}`.
- **Rotación segura:** `scripts/phase4-keys.py rotate --profile <p> [--apply]` crea un archivo de custodia cifrado con `{p}-backup.key` en `keys/backups/` (`0o400`) y genera la nueva clave sin eliminar claves previas; `scripts/phase4-keys.py rewrap --profile <p> [--apply]` re-cifra bajo transacción verificada las 16 columnas binarias registradas.

---

## 5. Retención técnica y copias de seguridad consolidadas

- **Retención (`scripts/retention.py` / `app/platform/retention.py`):** vista previa por defecto para 8 categorías (`conversations`, `reflection_drafts`, `activity_events`, `audit_events`, `generated_reports`, `statistical_runs`, `temp_files`, `withdrawn_participants`), exige `--confirm CONFIRMAR-RETENCION-<PERFIL>` para mutar, verifica sesiones activas, trabajos en curso y ejecuciones estadísticas revisadas, registra `AuditEvent(event='retention.executed')` y nunca inventa plazos legales institucionales.
- **Copias y restauración (`scripts/protected-backup.py`):** cifra con AES-256-GCM el paquete consolidado de `postgres.dump`, `documents.tar`, instantáneas `.snapshot` de Qdrant y configuración saneada (sin contraseñas ni llaves) junto a manifiesto externo e interno con fechas, perfil, versiones, tamaños y sumas SHA-256. La verificación levanta contenedores aislados efímeros (`postgres:17-alpine`, `qdrant/qdrant:v1.15.5` y `backend`) comprobando `alembic check`, hashes Argon2id, integridad documental SHA-256, puntos restaurados en Qdrant, descifrado de turnos del tutor y reflexiones, instrumentos y validación criptográfica completa de `StatisticalRun`.
