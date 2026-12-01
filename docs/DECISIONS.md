# Decisiones de arquitectura

## ADR-01 · Monolito modular y mismo origen

FastAPI mantiene todas las reglas y permisos en un único servicio de aplicación. Nginx sirve Angular y proxifica la API. Esto simplifica sesiones con cookies, gestión de errores, streaming y operación local.

## ADR-02 · Angular 20 y actualización antes de uso real

Se conserva la versión solicitada. Angular 20.3 admite Node 24, TypeScript 5.9 y RxJS 7.8. Se fijaron Angular 20.3.35 y Angular CLI 20.3.43. El calendario oficial sitúa el fin de LTS de Angular 20 el 28 de noviembre de 2026. Se requiere revisar la actualización a una línea con soporte antes de usar datos reales. Angular CDK y ECharts quedan previstos para controles y estadísticas que los necesiten. [Compatibilidad](https://angular.dev/reference/versions) · [Calendario](https://angular.dev/reference/releases).

## ADR-03 · Persistencia y versiones

Se eligieron Python 3.12, PostgreSQL 17 y Qdrant 1.15.5, con imágenes ARM64 comprobadas. FastAPI, SQLAlchemy, Alembic, Pydantic y Psycopg se fijan en `backend/requirements.txt`. Las migraciones son la fuente de cambios de esquema y PostgreSQL decide qué versiones curriculares están vigentes. Se habilitará el índice real en el bloque del dominio.

## ADR-04 · Inferencia local en Apple Silicon

Ollama corre nativo con funciones cloud deshabilitadas. Qwen3 4B es el modelo inicial de orientación en español. BGE-M3 es el modelo multilingüe inicial de embeddings. Ambos son configurables. El rendimiento del tutor se evaluará con RAG y su protocolo real. [Qwen3 4B](https://ollama.com/library/qwen3:4b) · [BGE-M3](https://ollama.com/library/bge-m3) · [Ollama y Docker en Mac](https://ollama.com/blog/ollama-is-now-available-as-an-official-docker-image).

## ADR-05 · Sesiones revocables y entorno de prueba

El servidor guarda solo el digest del token aleatorio. Las cookies se configuran según el origen HTTP de demo o HTTPS institucional. El perfil institucional tiene sus propios volúmenes, claves y cuentas ficticias. La fase 1 admite únicamente cuentas marcadas como demostración.

## ADR-06 · Identidad editable y recursos locales

Un archivo JSON local reúne nombre, institución, localidad, paleta, tipografías y rutas de imagen. Nginx lo sirve como recurso independiente de la compilación. El logotipo provisional es un monograma geométrico dibujado para la demo. La referencia API se sirve como OpenAPI JSON sin depender de un visor externo.

## ADR-07 · Ruta de actualización de Angular

Se mantiene Angular 20.3 durante esta fase. El calendario principal sitúa el final de LTS de Angular 20 el 28 de noviembre de 2026. La propuesta es actualizar en una rama separada a Angular 21 y revisar compatibilidad de Lucide y del lockfile. Angular 21 conserva Node 24 y TypeScript 5.9. Ejecutar después la compilación, el ingreso, la navegación por roles, carga de archivos y laboratorio. Si se adopta Angular 22 después, preparar el cambio de TypeScript a 6.0 en un bloque independiente. [Calendario](https://angular.dev/reference/releases) · [Compatibilidad](https://angular.dev/reference/versions) · [Guía oficial](https://angular.dev/update-guide?v=20.0-21.0&l=1).

## ADR-08 · Extractores y alcance documental

Se eligieron pypdf 6 para PDF con texto y python-docx 1.2 para párrafos y tablas DOCX. pypdf usa una licencia BSD y python-docx usa MIT. PyMuPDF ofrece AGPL o licencia comercial. Los PDF conservan página y DOCX conserva número de bloque, párrafo o fila cuando corresponde. El texto sin OCR queda identificado para revisión. [pypdf](https://github.com/py-pdf/pypdf/blob/main/LICENSE) · [python-docx](https://github.com/python-openxml/python-docx/blob/master/LICENSE) · [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright).

## ADR-09 · Estado persistido y búsqueda verificable

API y worker usan el mismo backend. Los metadatos, permisos, aprobaciones y fuentes verificadas viven en PostgreSQL. Los vectores son reconstruibles. La colección usa coseno y detecta la dimensión a partir de la respuesta de Ollama. Los contenidos se agrupan con objetivo estimado de 520 tokens y solapamiento de 60, configurables dentro de 400–700 y 0–120 respectivamente. El puntaje mínimo inicial es 0,47 y se ajustará con un conjunto curricular de consulta validado. Ollama se mantiene nativo en loopback. [Embeddings de Ollama](https://docs.ollama.com/api/embed) · [Consulta de Qdrant](https://api.qdrant.tech/api-reference/search/query-points).

## ADR-10 · Tiempos persistidos y pausa dentro de la fase

La fase activa y la condición de pausa se representan por separado. El reloj se proyecta a partir de PostgreSQL con una ventana configurable de interacción y un tope por fase. La falta de interacción detectable cuenta como una categoría independiente. La revisión de meta confirmada, transiciones y acciones idempotentes permiten recuperar el trabajo tras reiniciar o desconectar.

## ADR-11 · Respuesta estructurada con publicación diferida

La integración usa Qwen3 4B nativo sobre Apple Silicon. Se comprobó Ollama 0.32.15 y la capacidad `thinking`. El proveedor envía `think: false` por defecto, recibe JSON incremental y cuenta el primer token de texto. El servidor publica etapas SSE y la respuesta completa validada. Los estudiantes reciben una pregunta y enlaces con autorización vigente. Los detalles de medición quedan en laboratorio. [API de chat](https://docs.ollama.com/api/chat) · [Razonamiento](https://docs.ollama.com/capabilities/thinking) · [Salidas estructuradas](https://docs.ollama.com/capabilities/structured-outputs).

## ADR-12 · Versiones de prompt y configuraciones de laboratorio

Las instrucciones se registran por versión y huella, conservando los turnos anteriores. La segunda versión acota la orientación a una frase completa y una pregunta y separa los números de fuente del texto. El modo enfocado usa la temperatura configurada y hasta tres fragmentos por defecto. El exploratorio usa temperatura 0,35 y hasta dos fragmentos. Se comparan sobre el mismo modelo. La concurrencia inicial es dos consultas por instancia de API.

## Decisiones del Sprint 3

1. Conservamos el estado intermedio `reflection_pending` tras la ejecución. Abrir la ficha crea el estado `reflection`. Su presentación valida los eventos y crea el resumen en la misma transacción. Esto preserva las transiciones comprobadas en la fase 3.
2. El apoyo y la autorización de compartir son independientes. Las notas docentes versionadas conservan su fuente y no modifican las respuestas ni mediciones.
3. El programa es sintético en perfiles HTTP y HTTPS. El calendario comprueba periodicidad, grado, oferta, docente y versión aprobada. La asistencia se revisa con evidencia y tiene un historial aparte de las fases del sistema.
4. Ciframos campos sensibles nuevos con AES-GCM y una clave externa por perfil. Las copias usan otra clave. PostgreSQL sigue siendo fuente de verdad. La protección de los datos históricos y los volúmenes requiere otra etapa. [Documentación de AES-GCM en cryptography](https://cryptography.io/en/latest/hazmat/primitives/aead/)
5. Conservamos Qwen3 4B, BGE-M3 y el límite de dos inferencias. Enfocada y exploratoria consultan el mismo número de fragmentos. El prompt registrado `ausubel-3` refuerza la pertinencia conceptual, la comprobación lingüística y la distinción entre frase y pregunta. La semilla de muestreo facilita ensayos comparables. El precalentamiento es explícito para roles autorizados y comparte capacidad.

6. Se mantiene la ventana de contexto de 4096 tokens, el máximo de 180 tokens de salida y la retención de los modelos en memoria. El precalentamiento puede ejecutarse antes de la sustentación. La aplicación evita una caché de consultas de estudiantes. La cola corta protege las dos inferencias concurrentes y sus rechazos se reportan en el ensayo.

## ADR-13 · Liberación de instrumentos y gobierno de datos científicos

Los reactivos y reglas se guardan como definición inmutable, con huella desde el primer paso de revisión. El identificador de reactivo depende de versión y posición. Cada envío fija la regla de puntuación y persiste un resultado cifrado. Las autorizaciones, incidencias, respuestas y calificaciones reutilizan el servicio autenticado de la fase 4.

Demo usa una categoría propia con recorridos piloto y experimental en cohortes diferentes. Los estudios reales quedan configurables en preparación y bloqueados para participantes, administración y exportación. El centro registra referencias de custodia y revisiones. La aprobación psicométrica queda en manos del equipo investigador.

La matriz evalúa elegibilidad por datos observados y conserva la decisión analítica como registro separado. El CSV de pares incluye pares completos con y sin asistencia suficiente y permite auditar el efecto del umbral. Las filas sin par se conservan en la matriz.

## ADR-14 · Motor estadístico determinista y exactitud en Wilcoxon

El módulo `backend/app/research/analysis/` se ejecuta dentro del monolito FastAPI con versiones fijadas (`numpy==2.3.5`, `scipy==1.16.3`, `reportlab==5.1.2`) en `backend/requirements.in` y `backend/requirements.txt`. Se evitaron servicios externos y cualquier participación de LLM en cálculos o decisiones. Para Wilcoxon con $n_{\neq 0} \le 50$, se implementa la distribución bilateral condicional exacta sobre rangos medios con empates sin fabricar un estadístico $Z$; para muestras mayores o modo asintótico explícito se usa `scipy.stats.wilcoxon` con corrección por continuidad opcional y $r$ de Rosenthal sobre $n_{\neq 0}$. Las diferencias frente a IBM SPSS en cuartiles (`linear`) y Wilcoxon se documentan en [STATISTICAL_ANALYSIS.md](STATISTICAL_ANALYSIS.md).

## ADR-15 · Ejecuciones congeladas, PDF determinista y control de retiros

Cada análisis persiste una instantánea canónica, los resultados, el código del motor y el informe PDF A4 (`reportlab` con `invariant=1` y gráficos vectoriales) cifrados con AES-256-GCM en PostgreSQL, sin escribir artefactos temporales en disco. Antes de leer, revisar o descargar una ejecución previa, `verify_contributors` valida contra PostgreSQL que los participantes contribuyentes sigan activos y autorizados (`409` ante retiro o revocación posterior). Los gráficos interactivos de la interfaz usan SVG nativo alineado con los tokens de identidad para evitar dependencias externas en Angular 20.

## ADR-16 · Diagnóstico de CP-08 y consulta semanal del planificador

Los registros históricos de `tutor_generation_metrics` mostraron rechazos intermitentes (`unsupported_model`) cuando `Qwen3 4B` declaraba ausencia de soporte tras haber recuperado fragmentos válidos por encima del umbral (`0,47`). Se registró instrumentación detallada (`retrieved_sources`, `usable_sources`, `top_score`, `initial_output_gate`, `generation_attempts`, `retry_status`) y un reintento acotado sin historial previo (`focused`) cuando existen fuentes recuperadas y el fallo es `unsupported`, manteniendo intactos el umbral de similitud y todas las puertas de validación. Además, `GET /api/planning/goals` omite el límite por defecto de 100 registros cuando se consulta una ventana acotada (`start` y `end` $\le 31$ días) para evitar truncamientos silenciosos en agendas con historial acumulado.

## Fase 7 · Consolidación y entrega (`1.0.0-rc.1`)

## ADR-17 · Actualización a Angular 21 LTS en rama independiente

Con el soporte activo de Angular 20 próximo a expirar y verificada la compatibilidad de `lucide-angular@1.0.0` (`13.x–21.x`), Node `v24.21.0` y TypeScript `5.9.3`, se ejecutó la migración oficial a Angular `21.2.26` y Angular CLI `21.2.31` en la rama `chore/angular-21`, incorporando `provideBrowserGlobalErrorListeners()` en `main.ts` y validando los cuatro portales antes de integrar en `main`.

## ADR-18 · Cola FIFO acotada sin servicios adicionales y precalentamiento sintético

Para eliminar rechazos tempranos en ráfagas sin añadir Redis ni exceder las 2 inferencias simultáneas soportadas en Ollama local, `app/tutor/queue.py` implementa una cola FIFO acotada en memoria de aplicación (`limit=2`, `max_waiting=6`, `timeout_seconds=20`, límite de 1 solicitud activa por actor y separación de métricas estudiante/laboratorio), emitiendo eventos SSE reales únicamente ante espera efectiva. El precalentamiento (`app/tutor/warmup.py`) usa solicitudes sintéticas mínimas con `keep_alive="10m"`.

## ADR-19 · Anillos versionados AES-256-GCM y cifrado histórico de conversaciones

`backend/app/study/private.py` adopta sobres `AK2` con identificador de clave explícito vinculado en AAD manteniendo lectura retroactiva transparente para registros legados `v1` (`k1`). La migración `20261130_0010` y `app/tutor/protection.py` trasladan `question`, `answer`, `guiding_question` y `lab_excerpt` a columnas cifradas `payload`, agregando `has_check` booleano para conservar consultas de verificación sin exponer texto histórico en claro.
