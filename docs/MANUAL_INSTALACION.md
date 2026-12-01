# Manual de Instalación, Operación y Mantenimiento Local

*Despliegue reproducible, perfiles HTTP/HTTPS, Ollama nativo en Apple Silicon y solución de fallos*

Ausubel Edu opera 100 % en local sin depender de nube ni APIs externas. Este manual detalla los requisitos verificados en macOS Apple Silicon (Apple M4 Pro) y el flujo estándar de operación.

## 1. Prerrequisitos y arquitectura local

Asegúrate de contar con Docker Desktop (con Compose v2+), Ollama nativo ejecutándose en `127.0.0.1:11434` con `qwen3:4b` y `bge-m3:latest` descargados, Python `3.12+` con `uv`, y Node.js `v24+` (para compilación local o auditorías npm).

| Componente | Función local | Puerto / Exposición |
| --- | --- | --- |
| Frontend Nginx HTTP | Perfil demo y SPA Angular 21 LTS | 127.0.0.1:4280 (solo loopback) |
| Frontend Nginx HTTPS | Perfil institucional TLS local (RSA 3072) | 127.0.0.1:4443 (solo loopback) |
| Backend FastAPI + Worker | API síncrona/SSE y cola documental | Solo red interna Docker (8000) |
| PostgreSQL 17 Alpine | Persistencia relacional y cargas AES-256-GCM | Solo red interna Docker (5432) |
| Qdrant v1.15.5 | Colecciones vectoriales aisladas por perfil | Solo red interna Docker (6333) |
| Ollama nativo | Inferencia `qwen3:4b` y embeddings `bge-m3` | 127.0.0.1:11434 (host.docker.internal) |

## 2. Verificación previa e instalación reproducible con Makefile

Ejecuta las comprobaciones iniciales antes de levantar contenedores. Si Ollama no responde en tu terminal, exporta `OLLAMA_HOST=127.0.0.1:11434`.

```sh
make check                 # Verifica Docker, Ollama, modelos, espacio, claves y puertos
make start-demo            # Configura .env, credenciales ficticias, claves e inicia perfil demo
make start-institutional   # Genera TLS localhost, claves institucionales e inicia perfil HTTPS
```

## 3. Operación cotidiana y verificación de estado

Usa los comandos estándar para precalentar modelos, revisar salud y ejecutar baterías de prueba:

```sh
make status                # Estado de contenedores de ambos perfiles y resumen de claves
make preheat-demo          # Carga sintética controlada de qwen3:4b y bge-m3
make test-smoke            # Comprobación rápida de plataforma y cola FIFO
make test-security         # Pruebas unitarias de claves/retención y auditoría HTTP/HTTPS
make stop-demo             # Detiene contenedores demo conservando volúmenes
```

![Verificación visual del estado en línea y cola acotada del tutor.](assets/manuales/adm-preheat.png)
*Verificación visual del estado en línea y cola acotada del tutor.*

## 4. Respaldo periódico, migración y solución de incidencias

Si tras reiniciar Docker un contenedor `worker` arranca milisegundos antes de PostgreSQL, vuelve a ejecutar `docker compose up -d --wait` (o `make start-demo`). Antes de actualizar imágenes o claves, genera y verifica un respaldo consolidado.

```sh
make backup-demo && make verify-demo
docker compose --profile demo exec -T backend alembic check
```
