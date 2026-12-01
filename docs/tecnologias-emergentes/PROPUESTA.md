# Propuesta de Proyecto — Tecnologías Emergentes

**Título oficial del proyecto:**  
**Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.**

---

## 1. Contexto y continuidad tecnológica

Ausubel Edu parte de una base funcional consolidada y etiquetada como versión candidata `v1.0.0-rc.1` (rama `main` en el commit `76d7906`), ejecutada íntegramente en entorno local para demostración académica e investigación educativa controlada (`demo` HTTP e `institutional` HTTPS). Para la asignatura **Tecnologías Emergentes**, la plataforma se adapta y amplía sobre una rama independiente (`feature/tecnologias-emergentes`) articulando tres ejes tecnológicos sin reconstruir ni alterar su metodología científica ni habilitar participación de menores reales:

1. **Automatización de procesos con `n8n`:** incorporación del perfil opcional de Docker Compose `automation` con `n8n` local autenticado (`docker.n8n.io/n8nio/n8n:1.94.1`) conectado únicamente a la red de aplicación (`web`), orquestando cinco flujos exportables en JSON (`AUT-01` a `AUT-05`) mediante endpoints acotados de FastAPI protegidos con token de servicio.
2. **DevOps, CI/CD y contenedorización:** estandarización de pipelines en GitHub Actions (`.github/workflows/ci.yml` y `.github/workflows/local-ollama-e2e.yml`) que separan la validación reproducible sin LLM externo (compilación Angular 21 LTS, auditoría de dependencias, análisis estático Ruff, pruebas unitarias, migraciones Alembic e integración PostgreSQL/Qdrant, construcción Docker y chequeo de secretos) de las pruebas locales que requieren **Ollama** y GPU unificada **Apple Silicon**.
3. **IA generativa y Prompt Engineering:** documentación formal y verificable de la arquitectura RAG sobre **Qdrant** y **BGE-M3**, versionado de prompts pedagógicos (`ausubel-1`, `ausubel-2`, `ausubel-3`), pistas socráticas graduadas en 4 niveles, salida estructurada en JSON (`GroundedDraft`), validación estricta de citas (`output_gate`), defensa contra inyección de instrucciones y evaluación de latencia y estabilidad bajo `qwen3:4b`.

---

## 2. Alcance y límites explícitos

| Incluido en esta adaptación | Excluido deliberadamente |
| :--- | :--- |
| Perfil Compose opcional `automation` (`n8n` local en `127.0.0.1:5678`) y 5 workflows JSON exportables (`AUT-01`..`AUT-05`). | Montaje de `/var/run/docker.sock` o acceso directo de `n8n` a PostgreSQL o claves de cifrado. |
| Endpoints `/api/automation/*` y `/api/admin/automations*` con persistencia en PostgreSQL (`20261201_0011`) y extensión discreta del portal administrativo en Angular. | Despliegue en servicios cloud públicos (AWS, GCP, Azure, Vercel, n8n Cloud) o exposición a Internet. |
| Pipelines CI/CD en `.github/workflows/` validados localmente y documentación de runner local Apple Silicon para LLM. | Simulación de pruebas Ollama en runners GitHub-hosted o consumo no autorizado de APIs de OpenAI. |
| Documentación integral del curso (10 artefactos en `docs/tecnologias-emergentes/`) y regresión verificable. | Modificación de la metodología cuasi/preexperimental, eliminación de datos históricos o apertura a participantes reales. |

---

## 3. Discrepancia registrada con respecto a la rúbrica del curso

La rúbrica referencial de la asignatura menciona el uso de **APIs de OpenAI** en el componente de IA generativa. El proyecto mantiene de forma deliberada modelos locales ejecutados mediante **Ollama** (`qwen3:4b` para generación y `bge-m3:latest` para embeddings) sobre hardware local (**Apple M4 Pro**) por requisitos de privacidad de datos escolares, control de costos y funcionamiento sin conexión. Esta diferencia se deja explícitamente registrada en [`PROMPT_ENGINEERING.md`](PROMPT_ENGINEERING.md) y [`MATRIZ_RUBRICA.md`](MATRIZ_RUBRICA.md), sujeta a **confirmación docente pendiente** antes de incorporar o mantener definitivamente el proveedor local sin agregar APIs externas en la nube.
