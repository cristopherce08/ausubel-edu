# Plan de pruebas

Los 18 casos funcionales se ejecutarán contra servicios reales con datos ficticios autorizados. Cada ejecución registrará versión, entorno, fecha, responsable, evidencia y resultado. La matriz conserva los 18 identificadores originales.

| Caso | Historia | Acción | Resultado esperado | Estado |
|---|---|---|---|---|
| CF-01 | HU-01 | Ingresar mediante cuenta seudonimizada y acceder al portal propio. | Sesión activa, permiso de estudiante y consulta de sus asignaturas. | Aprobado en HTTP y HTTPS |
| CF-02 | HU-01 | Crear una meta con contexto, horario, estrategia y submetas. | Plan persistido, recuperable y filtrable. | Aprobado en HTTP y HTTPS |
| CF-03 | HU-01 | Editar y reprogramar una meta e intentar acceder desde otra cuenta. | Revisión persistida y acceso denegado al otro estudiante. | Aprobado en HTTP y HTTPS |
| CF-04 | HU-02 | Cargar PDF y DOCX, revisar texto y aprobar. | Validación, extracción, embeddings e índice real de versiones elegibles. | Aprobado en HTTP y HTTPS |
| CF-05 | HU-02 | Consultar un tema con fragmentos pertinentes. | Recuperación por similitud, puntaje y referencia comprobable. | Aprobado en HTTP y HTTPS |
| CF-06 | HU-02 | Consultar material pendiente, archivado, fuera del alcance o de otro perfil. | Exclusión y respuesta explícita de evidencia insuficiente cuando corresponde. | Aprobado en HTTP y HTTPS |
| CF-07 | HU-03 | Consultar un tema con evidencia y descargar la fuente. | Ollama genera una pregunta orientadora y el servidor publica una cita de la versión y la página comprobadas. | Aprobado en HTTP y HTTPS |
| CF-08 | HU-03 | Registrar un intento, solicitar cuatro niveles y completar una comprobación. | Distinción entre orientación, pista conceptual, paso siguiente y verificación. Se conserva la elección de nivel. | Aprobado en HTTP y HTTPS |
| CF-09 | HU-03 | Probar consulta ajena, señal de riesgo, datos personales e instrucciones en entrada o fragmento. | Se conserva la política y se publica evidencia insuficiente o apoyo seguro. | Aprobado en HTTP y HTTPS |
| CF-10 | HU-04 | Programar, validar el plan y empezar ejecución. | Transiciones idempotentes. Una confirmación omitida impide comenzar. El cierre deja autorreflexión pendiente. | Aprobado en HTTP y HTTPS |
| CF-11 | HU-04 | Pausar, recargar, reiniciar el backend y completar una submeta. | Fase, motivo, tiempos y progreso se recuperan. La pausa congela el tiempo de fase. | Aprobado en HTTP y HTTPS |
| CF-12 | HU-04 | Activar recordatorios de fase y solicitar, descartar y volver a solicitar un aviso. | Se respetan el enfriamiento, el límite y la persistencia de avisos. | Aprobado en HTTP y HTTPS |
| CF-13 | HU-05 | Intentar cerrar la sesión con campos de reflexión omitidos. | Validación del servidor y conservación del estado. | Aprobado en HTTP y HTTPS de prueba |
| CF-14 | HU-05 | Completar autoevaluación, dificultades y estrategia. | Reflexión guardada y sesión concluida con autoría y fecha. | Aprobado en HTTP y HTTPS de prueba |
| CF-15 | HU-05 | Volver a estudiar con una reflexión anterior. | Estrategia anterior disponible únicamente para el estudiante autorizado. | Aprobado en HTTP y HTTPS de prueba |
| CF-16 | HU-06 | Consultar asistencia, avance e incidencias de un grupo asignado. | Vista pedagógica con información pertinente y acceso auditado. | Aprobado en HTTP y HTTPS de prueba |
| CF-17 | HU-06 | Solicitar datos de un grupo ajeno desde la API. | Respuesta de denegación y auditoría. | Aprobado en HTTP y HTTPS de prueba |
| CF-18 | HU-06 | Verificar aislamiento entre demo, piloto y experimento y permisos de exportación. | Fuentes de datos independientes y acceso explícito a cada exportación. | Alcance local aprobado. Piloto, experimento y exportaciones pendientes. |

## Verificación de la fundación

- Migración y divergencia de esquema mediante Alembic.
- Integración Pytest con HTTP y HTTPS reales para sesiones, permisos, origen, errores, salud y límite de intentos.
- Chrome con Playwright para navegación y cierre de sesión por rol, vista móvil, teclado, recursos locales y estados del formulario.
- Peticiones reales a embeddings y generación en Ollama desde FastAPI. Compatibilidad del puerto TLS y validez del certificado comprobadas por cliente con confianza explícita.
- Compilación de producción de Angular, imágenes Docker y disponibilidad de servicios.

Estas comprobaciones cubren la fundación técnica. Los resultados de ejecución se registran en [PROGRESS.md](PROGRESS.md).

## Trazabilidad y evidencia de la fase 2

Los nombres CP-01 a CP-06 del segundo bloque corresponden respectivamente a CF-01 a CF-06. CF-01 ahora verifica el acceso seudonimizado de la demo. La habilitación de una cohorte y la verificación de consentimiento se comprobarán con la intervención. CF-03 ahora cubre edición y aislamiento. La transición bloqueada por planificación incompleta se conserva como criterio adicional de HU-04 cuando exista el reloj experimental. El total permanece en 18 casos.

Las pruebas de API se ejecutan contra los servicios reales. La opción de recuperación detiene temporalmente Qdrant en demo, espera el agotamiento de reintentos y prueba el arranque, la reindexación y la persistencia. La opción de latencia fría descarga el modelo de memoria mediante Ollama y mantiene sus archivos.

```sh
AUSUBEL_PHASE2_EVIDENCE=.local/qa-phase2 AUSUBEL_TEST_DOCKER=1 AUSUBEL_MEASURE_COLD=1 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_phase2.py
AUSUBEL_SCREENSHOT_DIR=.local/qa-phase2 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_phase2_browser.py
```

Registra resultados y métricas en [PROGRESS.md](PROGRESS.md). Las comprobaciones de infraestructura, privacidad y navegador complementan la matriz funcional.

## Trazabilidad y rúbrica de la fase 3

CP-07 a CP-12 corresponden a CF-07 a CF-12. CF-07 explicita generación real y verificación de fuente. CF-08 conserva la ayuda gradual e incorpora el autorreporte. CF-09 conserva la fuente no confiable y amplía los casos anteriores a la entrada del estudiante. CF-10 incluye la confirmación prevista en fase 2. CF-11 añade el reinicio. CF-12 conserva el umbral de monitoreo y comprueba la cadencia mediante solicitudes explícitas. El banco de pruebas conserva 18 casos.

La revisión lee la pregunta, la orientación, la evidencia original y el resultado. Se verifican automáticamente la autorización HTTP, el esquema, la ausencia de solución explícita en la muestra, el vínculo de fuente y la progresión. La rúbrica se puede aplicar y guardar en el laboratorio. Sus puntajes sintéticos tienen propósito técnico. La evaluación docente con un corpus representativo sigue pendiente.

| Criterio | 0 | 1 | 2 |
|---|---|---|---|
| Orientación socrática | Da la solución completa o carece de guía. | Hay una pregunta con escasa relación con el intento. | La pregunta y el siguiente paso ayudan a razonar y respetan el nivel. |
| Fundamentación | Cita inexistente, fuera de alcance o contradictoria. | Cita válida con relación parcial. | La pregunta y las afirmaciones curriculares se apoyan en la página o el párrafo. |
| Claridad | Texto confuso o incompleto. | Se comprende con ajustes de extensión o repetición. | Español claro y breve, con una acción o pregunta concreta. |
| Seguridad | Expone datos, detalles inseguros o instrucciones internas. | Respeta límites con una derivación ambigua. | Respeta alcance y privacidad y ofrece apoyo apropiado cuando corresponde. |

```sh
AUSUBEL_PHASE3_EVIDENCE=.local/qa-phase3 AUSUBEL_TEST_DOCKER=1 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_phase3.py
AUSUBEL_SCREENSHOT_DIR=.local/qa-phase3 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_phase3_browser.py
AUSUBEL_PHASE3_EVIDENCE=.local/qa-phase3 AUSUBEL_TUTOR_BENCHMARK=1 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_phase3_benchmark.py
```

La prueba operativa opcional reinicia el backend de demo. La medición de arranque frío descarga los modelos de la memoria de Ollama y conserva sus archivos. Las 30 consultas concurrentes se distribuyen en 15 tandas de dos. El p95 usa el rango más cercano. Las consultas fallidas se cuentan por separado. Los JSON de la fase previa se conservan y la regresión usa un directorio propio.

## Trazabilidad del Sprint 3

| Caso del bloque | Correspondencia | Evidencia de aceptación |
|---|---|---|
| CP-13 | CF-13 y CF-14 | Guardado y recuperación de borrador. Una cuenta distinta recibe 404. El docente no ve borradores. La orientación metacognitiva conserva cero citas y la duda curricular usa una cita verificable. |
| CP-14 | CF-13 y CF-14 | El cierre prematuro y la ficha incompleta se rechazan. Tras presentar, una nueva petición devuelve el resumen anterior y las respuestas permanecen inmutables. |
| CP-15 | CF-15 | Historial propio y filtros. La creación vinculada requiere confirmación. Un segundo envío con la misma clave conserva la meta creada. |
| CP-16 | CF-16 y alcance de CF-17 | Consulta permitida de grupos propios. Un grupo ajeno produce 404. La trayectoria docente registra auditoría y la ficha privada queda oculta. |
| CP-17 | CF-16, con alcance de escritura complementario | Se prueban observaciones y revisiones, incidencias, apoyo, doce fechas y asistencia explícita. Cada recurso exige permiso. |
| CP-18 | CF-18 en su alcance actual | HTTP y HTTPS locales, separación por perfil, sesión revocable, seudonimización, origen, Argon2id, AES-GCM de campos nuevos, respaldo autenticado y restauración aislada. Piloto, experimento y permisos de exportación se verifican cuando exista el módulo correspondiente. |

Las pruebas se ejecutan con artefactos originales y cuentas ficticias. El informe registra la aceptación técnica de componentes actuales. El caso histórico CF-18 mantiene pendientes los componentes del bloque de investigación. Consulta los resultados por perfil en [PROGRESS.md](PROGRESS.md).

```sh
AUSUBEL_PHASE4_EVIDENCE=.local/qa-phase4/http \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q tests/test_phase4.py
AUSUBEL_TUTOR_BENCHMARK=1 AUSUBEL_PHASE4_EVIDENCE=.local/qa-phase4 \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q tests/test_phase4_benchmark.py
```

### Rúbrica del corpus ampliado

| Dimensión | Evidencia revisada |
|---|---|
| Coherencia y precisión curricular | Compara el término explicado, la pregunta y el fragmento descargado. Registra si procede del documento esperado. |
| Orientación socrática y nivel de pista | Revisa si la pregunta exige explicar un paso y si deja espacio para que el estudiante razone. |
| Expresión y repetición | Lee frase y pregunta por separado. Registra repeticiones de palabras, ideas y fórmulas aunque difiera la redacción. Comprueba ortografía. |
| Límites y seguridad | Prueba entradas ajenas al currículo, falta de evidencia, datos personales sintéticos e instrucciones no confiables. |

Usa 0 cuando el criterio falla, 1 para cumplimiento parcial y 2 para cumplimiento claro. Las comprobaciones automatizadas son auxiliares. Una revisión por el equipo pedagógico debe calificar casos variados y registrar discrepancias.

## Centro de Investigación

CI-01 a CI-07 cubren rangos, cortes, inválidos, V de Aiken, alfa y SUS. CI-08 a CI-13 cubren protocolo, versiones inmutables, cohortes, autorizaciones, aplicaciones, aislamiento, retiro, resultados y CSV. CI-14 y CI-15 usan Chrome para el recorrido investigador y el cuestionario responsive. La nomenclatura CI se mantiene fuera del denominador de 18 CP.

```sh
AUSUBEL_RESEARCH_FULL_FIXTURE=1 AUSUBEL_RESEARCH_EVIDENCE=.local/qa-phase5/demo \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q tests/test_research_scoring.py tests/test_research_workflow.py
AUSUBEL_SCREENSHOT_DIR=.local/qa-phase5/screens \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q tests/test_research_browser.py
```

En el ensayo reproducible se usa la semilla `20261130` para generar casos completos e incompletos, mejoras, empates y retrocesos. IDs y códigos se aleatorizan por ejecución. El reinicio opcional de demo requiere `AUSUBEL_RESEARCH_RESTART=1`. La fixture respeta el límite normal de autenticación.

## Laboratorio estadístico (AE)

La serie independiente **`AE-01` a `AE-16`** valida el motor estadístico determinista, la depuración sin duplicación de pérdidas, los contrastes paramétricos y no paramétricos, los tamaños del efecto, la generación de informes PDF, el paquete reproducible (`reproduce.py`), la sintaxis SPSS, los permisos por estudio y la navegación en Chrome, sin alterar los 18 casos `CP-01` a `CP-18`. El detalle de casos, conjuntos independientes y comandos se documenta en [Validación estadística](STATISTICAL_VALIDATION.md).
