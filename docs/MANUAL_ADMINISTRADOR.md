# Manual del Administrador

*Supervisión de servicios, precalentamiento de modelos, cuentas, claves cifradas, retención y respaldos*

El rol administrador opera la infraestructura local en HTTP (`demo`) o HTTPS (`institutional`), supervisa Ollama y gestiona catálogos académicos, cuentas ficticias, claves AES-256-GCM, retención y copias de seguridad.

## 1. Servicios locales, cola del tutor y precalentamiento de modelos

En la vista **Inicio** (`#servicios`) verificas en tiempo real el estado de **PostgreSQL**, **Qdrant**, **Ollama** y **Modelos configurados** (`qwen3:4b` y `bge-m3:latest`).

Pulsa **Precalentar modelos** antes de iniciar una sesión o presentación para cargar ambos modelos en memoria GPU/RAM mediante solicitudes sintéticas mínimas (sin datos reales) y reducir la latencia fría.

![Panel de servicios locales y estado de precalentamiento en Administración local.](assets/manuales/adm-preheat.png)
*Panel de servicios locales y estado de precalentamiento en Administración local.*

## 2. Gestión de cuentas ficticias y catálogos académicos

En **Cuentas**, **Gestión académica** y **Grupos** administras periodos, niveles, grados, secciones, asignaturas, unidades, temas, matrículas y asignaciones docentes.

Al crear o restablecer contraseñas se exige un mínimo de **16 caracteres**, cifrado Argon2id y revocación inmediata de sesiones activas al cambiar rol, estado o contraseña.

![Administración de cuentas seudonimizadas con acciones accesibles y diseño responsivo.](assets/manuales/adm-cuentas.png)
*Administración de cuentas seudonimizadas con acciones accesibles y diseño responsivo.*

## 3. Gestión versionada de claves AES-256-GCM y cifrado histórico

Las claves locales residen fuera del repositorio en `~/.local/share/ausubel-edu/keys/` con permisos `0o700` en directorio, `0o444` en `*-fields.key` y `0o400` en `*-backup.key`.

El sistema admite anillos versionados (`v2`, claves `k1`, `k2`, `k3`...) para rotar claves sin perder acceso a registros históricos, custodiando copias cifradas de llaves previas.

```sh
python3 scripts/phase4-keys.py status
uv run --no-project --python 3.12 --with cryptography python scripts/phase4-keys.py verify --profile demo
python3 scripts/phase4-keys.py rotate --profile demo --apply   # vista previa sin --apply
python3 scripts/phase4-keys.py rewrap --profile demo --apply
python3 scripts/protect-historical.py --profile institutional
```

## 4. Políticas técnicas de retención (vista previa obligatoria)

`scripts/retention.py` opera siempre en modo vista previa y requiere confirmación explícita (`--apply --confirm CONFIRMAR-RETENCION-<PERFIL>`) además de validar sesiones activas y revisiones estadísticas.

```sh
make retention-preview-demo
make retention-preview-institutional
```

## 5. Copias de seguridad consolidadas y prueba de restauración aislada

`scripts/protected-backup.py` empaqueta PostgreSQL (`pg_dump`), colecciones Qdrant (`.snapshot`), archivos en `/app/storage` y configuración saneada con manifiesto SHA-256 bajo cifrado AES-256-GCM, y valida restauración completa en contenedores aislados.

```sh
make backup-demo && make verify-demo
make backup-institutional && make verify-institutional
```
