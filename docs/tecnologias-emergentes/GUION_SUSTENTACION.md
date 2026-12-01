# Guion de Sustentación Oral — Tecnologías Emergentes

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*  
**Rama:** `feature/tecnologias-emergentes` (base etiquetada preservada: `v1.0.0-rc.1`).

---

## 1. Estructura recomendada de exposición (10–12 minutos + ronda de preguntas)

| Bloque | Tiempo | Idea fuerza y evidencia a mostrar |
| :--- | :---: | :--- |
| **1. Problema y objetivos** | 1.5 min | Necesidad de tutoría curricular anclada en fuentes y operación confiable en laboratorio escolar local sin filtrar datos a la nube ni requerir administración manual de Ollama, respaldos o alertas. |
| **2. Arquitectura y contenedores** | 2.0 min | Diagrama de redes `web` vs `data (internal)` en [`ARQUITECTURA.md`](ARQUITECTURA.md); 3 perfiles Compose (`demo`, `institutional`, `automation`); por qué `n8n` nunca ve Postgres ni `docker.sock`. |
| **3. Automatizaciones n8n + Portal Admin** | 3.0 min | Demo en vivo de `n8n` (`127.0.0.1:5678`), disparo de `AUT-01`..`AUT-05`, comprobación en `#automatizaciones` (`DEMO-ADM`) con persistencia tras reinicio y verificación de `403` en `institutional`. |
| **4. DevOps y CI/CD** | 2.0 min | Contraste claro entre `ci.yml` (verificación determinista sin LLM sobre `postgres:17-alpine` + `qdrant:v1.15.5` + Angular 21 + Ruff + `secrets check`) y `local-ollama-e2e.yml` para Apple Silicon, sin despliegues cloud ni pruebas simuladas. |
| **5. IA Generativa y Prompt Engineering** | 2.0 min | Prompts versionados con SHA-256 (`ausubel-3`), RAG BGE-M3 + umbral `0.47` + doble verificación PG, esquema JSON `GroundedDraft`, `output_gate`, reintento acotado, benchmark real (`36/36` `CP-08` en caliente) y **nota explícita de Ollama vs OpenAI API pendiente de validación docente**. |
| **6. Resultados, limitaciones y cierre** | 1.5 min | Regresión completa (`CP-01..CP-18` + Fase 8), limitaciones honestas (arranque en frío, ráfagas `>=4`, ausencia de participantes reales) y conclusiones. |

---

## 2. Banco de preguntas probables del jurado y respuestas técnicas

1. **¿Por qué no usaron OpenAI API (`gpt-4o-mini` / `text-embedding-3`) como indica la rúbrica?**  
   *Respuesta verificable:* Ausubel Edu nació bajo restricciones estrictas de privacidad escolar (menores y datos sensibles cifrados con AES-256-GCM en local) y operación offline sin costo recurrente por token. Usamos Ollama local (`qwen3:4b` + `bge-m3:latest`) manteniendo el mismo rigor de Prompt Engineering (versionado SHA-256, salidas JSON forzadas por esquema, RAG con citas verificables y mitigación de inyección). Esta diferencia quedó documentada de forma transparente en [`PROMPT_ENGINEERING.md`](PROMPT_ENGINEERING.md) y [`MATRIZ_RUBRICA.md`](MATRIZ_RUBRICA.md), pendiente de aceptación docente formal antes de evaluar un adaptador externo opcional.

2. **¿Cómo garantizan que `n8n` no comprometa la seguridad de PostgreSQL ni del servidor anfitrión?**  
   *Respuesta verificable:* Primero, `n8n` corre en el perfil opcional `automation` conectado solo a la red puente `web`; la red `data` es `internal: true`, por lo que `n8n` carece de ruta TCP hacia PostgreSQL o Qdrant. Segundo, no montamos `/var/run/docker.sock`. Tercero, toda comunicación va a endpoints acotados `/api/automation/*` en FastAPI autenticados con token de servicio validado por `hmac.compare_digest` y bloqueados (`403`) si `APP_PROFILE != "demo"`. En `AUT-05`, el backend crea instantáneas dentro de Qdrant sobre `data` y el cifrado AES-256-GCM de respaldos se ejecuta aparte en el equipo anfitrión con `scripts/automation-backup-sync.py`.

3. **¿Cómo prueban en CI un sistema que depende de un LLM local en Apple Silicon?**  
   *Respuesta verificable:* No fingimos ejecuciones de LLM en runners de GitHub. Dividimos el CI en dos workflows: `.github/workflows/ci.yml` ejecuta de verdad en `ubuntu-latest` todo lo determinista (Ruff, Angular `tsc`/build/`npm audit`, 42 tests unitarios, las 11 migraciones Alembic + pruebas FastAPI con Postgres/Qdrant donde `/api/health/ready` devuelve `503` honestamente sin Ollama, y compilación Docker); mientras `.github/workflows/local-ollama-e2e.yml` documenta y habilita la ejecución bajo demanda en un runner local Apple Silicon ARM64 cuando se requiera validar Ollama + Playwright.

4. **¿Qué pasa si `qwen3:4b` alucina o devuelve una respuesta sin respaldo del material?**  
   *Respuesta verificable:* El JSON estructurado obliga al campo `supported` y `sources` enteros. `output_gate` en `policy.py` verifica que todos los números citados pertenezcan a los fragmentos recuperados (`score >= 0.47` validados doblemente en PostgreSQL), que no contenga URLs, PII ni solución directa. Si falla por `unsupported`, `citation` o `question`, el tutor intenta una sola vez más limpiando el historial previo (`retry_context`, límite 6 s); si persiste la duda, responde `INSUFFICIENT` indicando que el material autorizado no alcanza.

5. **¿El sistema ya puede usarse mañana con estudiantes reales de un colegio?**  
   *Respuesta verificable:* Técnicamente la demostración está completa, pero **no** está habilitada para intervención humana real (`institutional_validated = false`, `Study.synthetic == True` exigido en laboratorio y cohortes). Antes se requieren consentimientos/asentimientos éticos, validación pedagógica presencial docente (`docs/PEDAGOGICAL_VALIDATION.md`) y aprobación formal de plazos legales de retención.
