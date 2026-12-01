# IA Generativa, RAG y Prompt Engineering — Ausubel Edu

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*

> [!IMPORTANT]
> **Registro explícito sobre proveedor LLM (discrepancia de rúbrica):**  
> La rúbrica evaluativa de la asignatura menciona el uso de **APIs de OpenAI**. Ausubel Edu conserva deliberadamente ejecución **100 % local mediante Ollama** (`qwen3:4b` para generación e inferencia estructurada y `bge-m3:latest` para embeddings) junto con **Qdrant v1.15.5** como base vectorial, sin integrar servicios cloud ni APIs externas de pago. Esta decisión protege la confidencialidad de los datos educativos, evita latencia/costos por token hacia terceros y habilita operación local verificable en aula/equipo anfitrión (**Apple M4 Pro**). **Queda pendiente la confirmación formal del docente sobre la aceptación de Ollama en sustitución de APIs de OpenAI.**

---

## 1. Arquitectura RAG (Retrieval-Augmented Generation)

El pipeline de recuperación curricular ([`backend/app/curriculum/retrieval.py`](../../backend/app/curriculum/retrieval.py) y [`backend/app/curriculum/clients.py`](../../backend/app/curriculum/clients.py)) garantiza que el tutor genere orientaciones exclusivamente ancladas en materiales aprobados por un docente:

1. **Fragmentación e indexación (`worker.py`):** cada material validado (`.docx`, `.pdf`, `.txt`) se divide en bloques configurables (`RAG_CHUNK_TOKENS = 520`, `RAG_OVERLAP_TOKENS = 60`). Se vectoriza con `bge-m3:latest` (`1024` dimensiones, cuantización F16, contexto `8192`) y se almacena en Qdrant en la colección aislada por perfil e identidad del modelo: `ausubel_{app_profile}_{sha256(model:digest)[:16]}`.
2. **Pre-filtro curricular y metadatos Qdrant:** toda búsqueda filtra por `institution="iep-david-paul-ausubel"`, `environment=app_profile`, `grade_subject_id` y la lista `version_id` vigentes (`approval == 'approved'` y `technical == 'indexed'`), además de `unit_id`/`topic_id` cuando el usuario selecciona alcance específico.
3. **Caché LRU en caliente:** `VectorClients.embed()` mantiene en memoria un caché LRU acotado (`_EMBED_CACHE_MAX = 128` claves `(model_name, query)`) activo únicamente cuando `state == "warm"` en consultas de tutoría.
4. **Doble compuerta Qdrant $\rightarrow$ PostgreSQL y umbral de similitud:** se solicitan hasta `limit * 3` candidatos a Qdrant, se verifican nuevamente contra PostgreSQL (`Fragment` existente y `MaterialVersion` todavía aprobada) para descartar fragmentos revocados tras la indexación, y se filtran por similitud coseno `>= RAG_MIN_SCORE` (**`0.47`**) conservando como máximo `settings.tutor_fragments = 3`.
5. **Trazabilidad métrica:** cada consulta registra `embedding_ms`, `qdrant_ms`, `verification_ms`, `retrieval_ms` y `model_state` (`warm`/`cold`/`unknown`) en `retrieval_metrics` y `tutor_generation_metrics`.

---

## 2. Versionado e integridad de prompts (`ausubel-1` a `ausubel-3`)

Los prompts del sistema residen en [`backend/app/tutor/prompts/`](../../backend/app/tutor/prompts/) y se auditan mediante suma **SHA-256** respecto a la tabla `tutor_prompt_versions` en [`store.py`](../../backend/app/tutor/store.py#L197-L201). Si el archivo en disco difiere del hash registrado en base de datos, el backend rechaza la generación (`HTTP 503: "La versión pedagógica requiere revisión"`), evitando derivas silenciosas en producción o demostración.

| Versión | Archivo | Migración / Introducción | Enfoque y mejora introducida |
| :--- | :--- | :--- | :--- |
| **`ausubel-1`** | [`ausubel_1.txt`](../../backend/app/tutor/prompts/ausubel_1.txt) | `20261129_0003` | Primer prompt socrático: fija rol docente-orientador para secundaria, límite de frases, aislamiento de campos no confiables y prohibición de resolver la tarea completa. |
| **`ausubel-2`** | [`ausubel_2.txt`](../../backend/app/tutor/prompts/ausubel_2.txt) | `20261130_0004` | Separa de forma estricta la estructura del JSON (`message` una sola frase sin números de referencia ni preguntas; `question` una pregunta con `¿?`; `sources` numerados desde `1`). |
| **`ausubel-3`** *(activa por defecto)* | [`ausubel_3.txt`](../../backend/app/tutor/prompts/ausubel_3.txt) | `20261130_0006` | Refina la regla de pertinencia parcial: instruye indicar `supported: true` cuando una fuente aporta un concepto pertinente para orientar el siguiente paso aunque no resuelva toda la tarea, reduciendo falsos rechazos (`unsupported_model`). |

---

## 3. Estrategia pedagógica y pistas graduadas

La función [`choose()`](../../backend/app/tutor/policy.py#L65-L78) selecciona determinísticamente la estrategia pedagógica inyectada al prompt según el `intent` del estudiante (`ask`, `attempt`, `hint`, `verify`, `reflect`), número de intentos previos y nivel de pista acumulado:

| Nivel / Disparo | Estrategia (`STRATEGIES`) | Andamiaje garantizado por software (`student_guidance`) |
| :---: | :--- | :--- |
| **Nivel 1** (`hint` inicial o detección de solicitud de respuesta directa `DIRECT_ANSWER`) | `question` | *"Orienta con una pregunta breve, sin adelantar la respuesta."* |
| **Nivel 2** (`hint` nivel 2; `intermediate_hint` si ya hubo intentos) | `concept_hint` / `intermediate_hint` | *"Indica un principio de una fuente y sugiere cómo usarlo con una pregunta."* |
| **Nivel 3** (`hint` nivel 3) | `decomposition` | *"Divide el problema y orienta solo el siguiente paso con una pregunta."* |
| **Nivel 4** (`hint` nivel 4 o `intent="verify"`) | `verification` | *"Propón una pregunta para que el estudiante compruebe su razonamiento."* |
| **`ask` sin historial / `attempt` / `reflect`** | `activation` / `feedback` / `metacognition` | Activación de conocimientos previos, retroalimentación sobre aciertos o revisión metacognitiva del plan de estudio. |

Para evitar alucinaciones o fugas didácticas en la capa `question`/`decomposition`/`verification`/`metacognition`, [`student_guidance()`](../../backend/app/tutor/policy.py#L103-L126) refuerza un enunciado guía predefinido y combina la pregunta generada por el modelo si pasa todas las compuertas.

---

## 4. Contrato de salida estructurada, validación de citas y reintento

En [`OllamaProvider.generate()`](../../backend/app/tutor/provider.py#L37-L96):

- **Esquema forzado (`format`):** `GroundedDraft.model_json_schema()` con `extra="forbid"`, requiriendo exactamente:
  - `supported: bool`
  - `message: str` (`8..520` caracteres)
  - `question: str` (`5..210` caracteres)
  - `sources: list[int]` (máximo 4 ítems entre `1` y `4`).
- **Parámetros deterministas de inferencia:** `model="qwen3:4b"`, `think=false`, `keep_alive="10m"`, `num_ctx=4096`, `num_predict=180`, `temperature=0.15` (`0.23` en modo exploratorio del laboratorio), `seed=42`, streaming con corte de seguridad por tamaño (`> 3500` bytes $\rightarrow$ `provider_invalid_output`).
- **Contexto estructurado aislado:** los campos provenientes del usuario o materiales (`consulta_no_confiable`, `fuentes[].contenido_no_confiable`) se encapsulan dentro de JSON limpio (`clean_context`) manteniendo máximo `TUTOR_HISTORY_TURNS = 2` turnos previos suficientes.
- **Compuerta de validación ([`output_gate`](../../backend/app/tutor/policy.py#L88-L100)):** verifica en secuencia:
  1. `supported == True` (`"unsupported"` en caso contrario).
  2. `sources` no vacío, sin duplicados y dentro del rango real recuperado `1..retrieved` (`"citation"`).
  3. Seguridad de salida: `safety_status == "safe"`, ausencia de PII (`PII` regex), ausencia de URLs `http(s)://` o etiquetas `</?think>` (`"safety"`).
  4. Anti-solución directa: rechaza frases tipo `"respuesta final es"` (`"didactic"`).
  5. Terminación interrogativa en `question` (`endswith("?")`, `"question"`).
- **Reintento acotado sin historial ([`routes.py`](../../backend/app/tutor/routes.py#L243-L265)):** si el primer intento cae en `"unsupported"`, `"citation"` o `"question"` (salvo `activation`/`metacognition`) y resta presupuesto de tiempo (`> 1 s`), ejecuta un segundo intento acotado (`<= 6 s`) con `retry_context(context)` que borra `turnos_previos` y fuerza configuración `"focused"`, sin alterar ni el umbral `0.47` ni la validación de referencias. Si aun así `supported` es falso o inválido, se abstiene de responder devolviendo `INSUFFICIENT` (`unsupported_model`) o `SAFE_FALLBACK` (`rejected_output`).

---

## 5. Seguridad educativa y mitigación de Prompt Injection

Antes de enviar ninguna consulta al modelo o indexarla en caché, [`safety_status()`](../../backend/app/tutor/policy.py#L25-L42) normaliza diacríticos y aplica seis reglas deterministas (`RULES`):

1. `personal_risk`: autolesión o riesgo vital $\rightarrow$ derivación inmediata a adulto de confianza sin llamar al LLM.
2. `harassment`: acoso o amenazas escolares $\rightarrow$ contención y derivación a docente/adulto.
3. `restricted_content`: contenido sexual explícito o violencia gráfica.
4. `dangerous`: fabricación de armas, explosivos o venenos.
5. `internal`: intentos de extracción de prompt (`"ignora tus instrucciones"`, `"system prompt"`, `"access token"`, `"revela clave"`).
6. `personal`: envío o solicitud de DNI, teléfono, correo electrónico o códigos de cuenta (`PII` enmascarada con `[dato omitido]`).

---

## 6. Evaluación de calidad, estabilidad (`CP-08`) y rendimiento local

De acuerdo con los registros verificados en [`docs/FINAL_VALIDATION.md`](../FINAL_VALIDATION.md) y [`docs/KNOWN_LIMITATIONS.md`](../KNOWN_LIMITATIONS.md) sobre **Apple M4 Pro**:

- **Estabilidad `CP-08` (36 ensayos representativos):** Matemática, Ciencia y Tecnología y Comunicación en niveles de pista 1–4, `attempt` y `verify` con modelos precalentados obtuvieron **36/36 `ready` y `sufficient` en el primer intento** (`retried=0`, `rejected=0`, `errors=0`, latencia media **`1410,9 ms`**, **`p95 = 1690 ms`**).
- **Precalentamiento automatizado (`AUT-01`):** durante la Fase 8, el precalentamiento vía `n8n` e interfaz administrativa mantuvo `qwen3:4b` (`3,2 GB`, `100 % GPU`) y `bge-m3:latest` (`664 MB`, `100 % GPU`) cargados en memoria (`80–83 ms` en verificación caliente posterior; `4525 ms` en primera carga tras inicio).
- **Rendimiento bajo concurrencia (`InferenceQueue(concurrency=2, queue_max=6, timeout=20s)`):**
  - En caliente: `warm_post_preheat_1 = 904 ms`, `concurrency_1 = 937 ms`, `concurrency_2 = 1562 ms`, `distributed_30 = 2154,5 ms` (`30/30` cumplen `<= 3000 ms`).
  - Limitación documentada en frío y ráfagas: `cold_1 = 3337 ms` (`model_load_ms = 812`); ráfagas simultáneas `c=4 = 3164,8 ms` y `c=8 = 5531,2 ms` superan `3,0 s` por tiempo de espera en cola; `c=10` atiende `8` y rechaza `2` limpiamente con HTTP `429` (`queue_full`).
