# Limitaciones Conocidas — Ausubel Edu (`1.0.0-rc.1`)

Este documento detalla con rigor técnico y académico las limitaciones vigentes del candidato a entrega `1.0.0-rc.1` tras concluir la Fase 7. Ninguna limitación fue ocultada ni compensada relajando criterios de seguridad o verificación.

---

## 1. Rendimiento bajo ráfagas concurrentes y arranque en frío

- El objetivo metodológico de investigación establece un tiempo medio de respuesta **<= 3,0 s** incluyendo el tiempo completo percibido por el estudiante (sin excluir el tiempo de espera en cola).
- En hardware local de referencia (**Apple M4 Pro**, Ollama nativo con `qwen3:4b` en 3,2 GB GPU + `bge-m3:latest` en 664 MB GPU, límite de concurrencia `2` y cola FIFO acotada de `6`):
  - **En caliente (`1` y `2` solicitudes simultáneas) y carga distribuida (`30` solicitudes en oleadas de 2):** se cumple holgadamente el umbral (`904 ms` tras precalentamiento, `937 ms` en `c=1`, `1562 ms` en `c=2`, `2154,5 ms` en carga distribuida de 30).
  - **Arranque en frío (`cold_1`):** `3337 ms` (supera 3,0 s por carga inicial de modelos en memoria `model_load_ms = 812 ms` + embedding en frío `836 ms`). **Mitigación obligatoria:** ejecutar **Precalentar modelos** (`POST /api/health/preheat` o `make preheat-*`) antes de cada sesión.
  - **Ráfagas simultáneas (`c=4` y `c=8`) e hipersaturación (`c=10`):** al mantener serialización de `2` inferencias simultáneas para proteger memoria unificada y estabilidad térmica, el tiempo total medio sube a **`3164,8 ms`** (`c=4`) y **`5531,2 ms`** (`c=8`), y en `c=10` se rechazan exactamente **`2/10`** solicitudes excedentes con HTTP `429` (`queue_full`). En consecuencia, **el requisito `<= 3 s` no se satisface en ráfagas simultáneas de 4 o más estudiantes enviando consultas en el mismo segundo**, aunque el sistema evita fallos y atiende ordenadamente hasta 8 solicitudes simultáneas (2 en ejecución + 6 en cola).

---

## 2. Estabilidad de `CP-08` y comportamiento del modelo local `qwen3:4b`

- Durante la Fase 6 se observaron casos históricos intermitentes de `unsupported_model` pese a existir fragmentos sobre el umbral (`0.47`), originados cuando `qwen3:4b` omitía citas `[n]`, devolvía JSON inválido o perdía anclaje tras varios turnos.
- En la Fase 7 se mantuvo `qwen3:4b` + umbral `0.47` + validación estricta de citas/reglas sin relajar criterios, incorporando reintento acotado sin historial previo ante compuertas `unsupported`, `citation` o `question` y caché LRU acotada de embeddings en consultas en caliente.
- En la evaluación sistemática de **36 ensayos representativos** (Matemática, Ciencia y Tecnología y Comunicación en niveles de pista 1 a 4, `attempt` y `verify`) con modelos precalentados, **36/36 (100 %)** resultaron válidos en el primer intento.
- **Limitación persistente:** debido a la naturaleza estocástica de un modelo local compacto (`4B`), consultas altamente ambiguas, material curricular redactado de forma muy fragmentaria o sesiones en frío sin precalentamiento aún pueden activar `insufficient_knowledge` o rechazo de salida por compuerta de seguridad. Esta condición se conserva deliberadamente por diseño: es preferible abstenerse o derivar al docente antes que alucinar.

---

## 3. Alcance de pruebas HTTPS en navegador automatizado (TLS autofirmado)

- El perfil `institutional` (`https://localhost:4443`) utiliza un certificado local autofirmado emitido por `scripts/local-tls.sh` (`CN=localhost`, RSA 3072, vigencia 45 días).
- La suite automatizada API (`httpx` con verificación explícita mediante `.local/tls/localhost.crt`) valida TLS completo extremo a extremo; sin embargo, Chrome automatizado en Playwright rechaza certificados autofirmados locales salvo instalación explícita en el almacén de confianza del sistema operativo (`Keychain`). Para uso institucional cotidiano en sala local o LAN privada debe importarse el certificado local confiable o emplear una CA interna institucional.

---

## 4. Cifrado selectivo y elementos en claro por diseño operativo

- El cifrado autenticado **AES-256-GCM** con anillos versionados cubre todos los textos sensibles de estudiante/docente/investigación (`study_reflections`, `learning_teacher_note_revisions`, `learning_protocol_incidents`, `intervention_attendance_reviews`, `tutor_turns`, `tutor_turn_sources`, `research_*`).
- Permanecen sin cifrado por diseño operativo en base de datos relacional/vectorial:
  1. Catálogo curricular, materiales curriculares aprobados (`material_versions.paragraphs`, `material_fragments.content`) y vectores derivados en **Qdrant** (requeridos para búsqueda semántica y similitud coseno).
  2. Títulos y metas estructuradas en `study_goals` / `learning_summaries` y eventos técnicos de telemetría (`tutor_generation_metrics`, `retrieval_metrics`, `audit_events`, `learning_events`) ligados a códigos seudonimizados (`EST-...`).
- Por ello, la operación institucional exige mantener habilitado el cifrado de disco completo del equipo anfitrión (**FileVault** en macOS) y custodia restringida de `~/.local/share/ausubel-edu/keys/`.

---

## 5. Limitaciones metodológicas, institucionales y estadísticas actuales

- **Bloqueo real activo:** ninguna cohorte ni estudio con participantes reales está habilitado en backend; toda evidencia actual proviene exclusivamente de datos sintéticos (`DEMOSTRACIÓN — DATOS SINTÉTICOS`).
- **Diseño preexperimental (`G: O1 → X → O2`):** sin grupo de control equivalente ni aleatorización, las variaciones observadas en ejecuciones reales futuras requerirán cautela causal frente a maduración, efecto de prueba y asistencia.
- **SPSS:** el Laboratorio Estadístico genera archivos de datos `.csv` y sintaxis `.sps` listos para auditoría externa, pero **no ejecuta IBM SPSS localmente** (motor independiente basado en Python/NumPy/SciPy verificable con `reproduce.py`).
- **Pendientes externos al software:** validación pedagógica presencial con docentes reales (`docs/PEDAGOGICAL_VALIDATION.md`), aprobación de comité de ética / dirección escolar, consentimientos firmados reales y política legal de plazos de retención de la institución.
