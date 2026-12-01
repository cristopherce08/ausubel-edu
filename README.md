# Ausubel Edu

Plataforma local de tutoría para el aprendizaje autorregulado de la I. E. P. David Paul Ausubel en Piura, Perú. La fase 4 incorpora autorreflexión, continuidad entre sesiones y seguimiento docente de demostración.

## Arranque de demostración

Requisitos probados en macOS ARM64. Docker Desktop con Compose, Python 3.12 o posterior, Ollama nativo y Git. Node 24 solo hace falta para desarrollo fuera de Docker.

1. Abre Docker Desktop y ejecuta Ollama en otra terminal con la nube deshabilitada.

   ```sh
   OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
   ```

2. Descarga los modelos una vez durante la preparación. Usa el host explícito para evitar heredar un servidor distinto de la configuración de tu terminal.

   ```sh
   OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:4b
   OLLAMA_HOST=127.0.0.1:11434 ollama pull bge-m3
   ```

3. Desde la raíz del repositorio, genera la configuración y levanta el entorno.

   ```sh
   python3 scripts/configure.py
   python3 scripts/phase4-keys.py
   python3 scripts/demo-credentials.py
   docker compose --profile demo up -d --build --wait
   docker compose exec -T backend python -m app.auth.seed < .local/demo-credentials.json
   curl --fail http://localhost:4280/api/health/ready
   ```

4. Abre [la aplicación](http://localhost:4280). Consulta `.local/demo-credentials.json` para la contraseña de cada código. El archivo tiene permisos locales y Git lo ignora.

| Código ficticio | Rol |
|---|---|
| `DEMO-EST` | Estudiante |
| `DEMO-DOC` | Docente |
| `DEMO-INV` | Investigador |
| `DEMO-ADM` | Administrador |

## Perfil HTTPS institucional de prueba

El entorno TLS usa su propia base de datos, almacenamiento vectorial y contraseñas ficticias. Se limita al equipo local.

```sh
python3 scripts/configure.py --institutional
python3 scripts/phase4-keys.py
python3 scripts/demo-credentials.py --institutional
./scripts/local-tls.sh
docker compose --env-file .local/institutional.env --profile institutional up -d --build --wait
docker compose --env-file .local/institutional.env exec -T backend python -m app.auth.seed < .local/institutional-credentials.json
curl --fail --cacert .local/tls/localhost.crt https://localhost:4443/api/health/ready
```

Abre [la aplicación HTTPS](https://localhost:4443). El certificado autofirmado dura 45 días. Para abrirlo sin advertencias, configura la confianza de ese certificado en el navegador de prueba. El comando con `--cacert` verifica el certificado de forma explícita.

## URLs y comandos

| Recurso | Demostración HTTP | Prueba HTTPS |
|---|---|---|
| Ingreso | [localhost:4280](http://localhost:4280) | [localhost:4443](https://localhost:4443) |
| API OpenAPI | [api/openapi.json](http://localhost:4280/api/openapi.json) | [api/openapi.json](https://localhost:4443/api/openapi.json) |
| Respuesta API | [api/health/live](http://localhost:4280/api/health/live) | [api/health/live](https://localhost:4443/api/health/live) |
| Disponibilidad | [api/health/ready](http://localhost:4280/api/health/ready) | [api/health/ready](https://localhost:4443/api/health/ready) |

Ollama escucha en `127.0.0.1:11434`. PostgreSQL, Qdrant y FastAPI se alcanzan por la red de Compose. El espacio administrativo consulta el detalle en `/api/health/services`.

```sh
docker compose --profile demo ps
docker compose --profile demo stop
docker compose --env-file .local/institutional.env --profile institutional stop
```

Para detener Ollama usa Ctrl+C en la terminal donde lo ejecutaste. Los comandos `stop` conservan los volúmenes. Tras el primer `--build`, puedes arrancar con `up -d --no-build --pull never --wait` reutilizando las imágenes locales.

Si Ollama se está ejecutando como proceso local de macOS con la etiqueta de este proyecto, detenlo con `launchctl remove local.ausubel-edu.ollama`. Puedes volver a iniciarlo con `ollama serve` como se muestra al inicio.

## Desarrollo y verificación

```sh
cd frontend
npm ci
npm run build
npm start
```

`npm start` sirve cambios en `http://localhost:4200` y usa la API del perfil demo en `4280`. Los comandos de verificación siguientes se ejecutan desde la raíz con `uv`, Chrome instalado y ambos entornos iniciados.

```sh
docker compose exec -T backend alembic check
docker compose exec -T backend python - < tests/check_local_models.py
uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short
AUSUBEL_TEST_ORIGIN=https://localhost:4443 uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short tests/test_foundation.py
```

Si cambias los modelos, actualiza las variables `OLLAMA_CHAT_MODEL` y `OLLAMA_EMBED_MODEL` del perfil y reinicia el backend con Compose. La identidad se configura en `frontend/public/brand/identity.json`. Los archivos de marca se sirven desde ese directorio en ambos perfiles.

## Estructura

```text
ausubel-edu/
├── frontend/           Angular, SCSS, identidad y recursos SVG
├── backend/            FastAPI, SQLAlchemy y migraciones Alembic
├── infrastructure/     Nginx y configuración de HTTPS local
├── docs/               Arquitectura, diseño, investigación y pruebas
├── scripts/            Configuración local, credenciales y certificado
├── tests/              Pytest, navegador y comprobación de Ollama
├── docker-compose.yml
├── .env.example
├── .gitignore
├── AGENTS.md
└── README.md
```

Empieza por [avances y siguientes entregas](docs/PROGRESS.md). Consulta [arquitectura](docs/ARCHITECTURE.md), [modelo relacional](docs/DATABASE.md), [seguridad](docs/SECURITY.md) y [protocolo científico](docs/RESEARCH.md) al desarrollar cada módulo.

## Uso de la fase 2

| Rol | Rutas activas bajo `/espacio/` |
|---|---|
| Administrador | `admin/academico`, `admin/grupos`, `admin/cuentas`, `admin/biblioteca`, `admin/laboratorio` |
| Docente | `teacher/mis-grupos`, `teacher/biblioteca` |
| Estudiante | `student`, `student/planificador`, `student/biblioteca` |
| Investigador | `researcher/laboratorio`, `researcher/biblioteca` |

1. En Gestión académica crea un periodo, una asignatura y su vinculación a cuarto de secundaria. Agrega unidades y temas.
2. En Grupos crea la sección del periodo, agrega el curso, matricula un estudiante ficticio y asigna al docente.
3. En Biblioteca, como docente, carga un PDF o DOCX sintético, revisa el texto extraído y aprueba la versión. Consulta su progreso hasta que aparezca Indexado.
4. En Laboratorio RAG selecciona la asignatura y consulta el índice. En Planificador, la cuenta del estudiante puede guardar sus propias metas y submetas.

Al arrancar, Alembic aplica la revisión `20261129_0002`. El comando habitual de Compose inicia el proceso `worker` con el mismo código del backend. La carga usa el volumen privado `curriculum_data` de su perfil.

```sh
docker compose --profile demo up -d --build --wait
docker compose --env-file .local/institutional.env --profile institutional up -d --build --wait
docker compose logs --tail=40 worker
```

El puerto 11434 permanece ligado a loopback. Tras construir las imágenes usa `--no-build --pull never` para iniciar sin descargas. Consulta las rutas de la API en [OpenAPI local](http://localhost:4280/api/openapi.json) y los procedimientos en [Plan de pruebas](docs/TEST_PLAN.md).

## API de la fase 2

| Ruta bajo `/api` | Métodos | Uso |
|---|---|---|
| `/academic/catalog/{kind}` | GET, POST | Lista y crea registros según el catálogo. |
| `/academic/catalog/{kind}/{entry_id}` | PUT | Edita los valores y el estado. |
| `/academic/accounts` | GET, POST | Lista y genera cuentas ficticias. |
| `/academic/accounts/{id}` y `/academic/accounts/{id}/password` | PUT | Actualiza roles o activación, o restablece la contraseña. |
| `/academic/courses`, `/academic/contexts`, `/academic/sections/{id}/roster` | GET | Consulta cursos, currículo autorizado y padrón docente. |
| `/planning/goals` | GET, POST | Lista por fechas, asignatura o estado. Crea una meta. |
| `/planning/goals/{id}` y `/planning/goals/{id}/history` | GET, PUT para la meta | Consulta o edita metas propias y consulta sus revisiones. |
| `/library/materials` | GET | Lista las versiones visibles según rol y alcance. |
| `/library/upload` | POST | Recibe multipart con archivo y metadatos. |
| `/library/versions/{id}`, `/file` y `/text` | GET | Consulta metadatos, descarga autorizada o revisión de extracción. |
| `/library/versions/{id}/approve`, `/archive`, `/reindex` y `/retry` | POST | Ejecuta operaciones de revisión y mantenimiento. |
| `/rag/search` | POST | Recupera fragmentos verificables y devuelve las mediciones. |

Las claves de catálogo son `periods`, `levels`, `grades`, `sections`, `subjects`, `curricula`, `offerings`, `units`, `topics`, `enrollments` y `teaching`. Cada escritura requiere sesión y el origen del perfil.

## Uso de la fase 3

1. Como estudiante, crea una meta en el planificador y abre Espacio de aprendizaje. Programa la sesión, inicia la planificación y confirma el plan para empezar la ejecución.
2. Consulta el material, inicia una submeta y pregunta al Tutor Ausubel. Puedes pedir una pista específica, revisar un intento o registrar una comprobación breve. La sesión guarda cambios, pausas y recordatorios.
3. Cierra la ejecución para pasar a autorreflexión pendiente. El portal docente muestra seguimiento de sus grupos. El investigador o administrador usa el Laboratorio pedagógico para evaluar consultas sintéticas.
4. Desde la raíz, construye ambos perfiles si cambió el código. Si las imágenes ya existen, usa el arranque local.

```sh
docker compose --profile demo up -d --build --wait
docker compose --env-file .local/institutional.env --profile institutional up -d --build --wait
curl --fail http://localhost:4280/api/health/ready
curl --fail --cacert .local/tls/localhost.crt https://localhost:4443/api/health/ready
```

Las duraciones de demostración son configurables con `STUDY_DEMO_*`. La demostración opera solo con cuentas ficticias, también en HTTPS. La intervención requiere un entorno experimental independiente y sus autorizaciones.

| Pantalla | Ruta |
|---|---|
| Espacio de aprendizaje | `/espacio/student/estudio` |
| Sesiones del grupo | `/espacio/teacher/mis-grupos` |
| Laboratorio pedagógico | `/espacio/researcher/pedagogia`, `/espacio/admin/pedagogia` |

| API bajo `/api` | Función |
|---|---|
| GET y POST `/study/sessions` | Listar y programar sesiones propias. |
| GET `/study/sessions/{id}` y `/events` | Consultar estado, plan y bitácora. |
| POST `/study/sessions/{id}/actions` | Transiciones, pausas, actividad y submetas. |
| POST `/study/sessions/{id}/alerts/{alert_id}` y `/checks/{turn_id}` | Resolver un aviso o una comprobación propia. |
| GET y POST `/study/sessions/{id}/turns` | Historial y nueva orientación mediante SSE. |
| POST `/study/sessions/{id}/turns/{turn_id}/cancel` | Cancelar una consulta en curso. |
| GET `/study/teacher/sections/{id}/sessions` | Seguimiento de cursos asignados. |
| GET y POST `/tutor/lab/turns` | Historial privado de laboratorio y evaluación técnica mediante SSE. |
| POST `/tutor/lab/turns/{id}/cancel` y PUT `/tutor/lab/turns/{id}/evaluation` | Cancelar y registrar rúbrica. |

El contrato está publicado en [OpenAPI local](http://localhost:4280/api/openapi.json). Las variables de modelo, contexto, retención y concurrencia están en `.env.example`. Las rutas y métricas se describen en [Arquitectura](docs/ARCHITECTURE.md) y [Pruebas](docs/TEST_PLAN.md).

## Fase 4 y sustentación

Ejecuta `python3 scripts/phase4-keys.py` una vez antes de actualizar instalaciones anteriores. Conserva las cuatro claves creadas fuera del repositorio. Compose monta únicamente la clave de campos del perfil activo. Al arrancar se aplican `20261130_0005` y `20261130_0006`.

| Rol | Ruta | Uso |
|---|---|---|
| Estudiante | `/espacio/student/estudio` | Planificar, consultar fuentes, pedir pistas, completar submetas y abrir la ficha |
| Estudiante | `/espacio/student/reflexion?sesion=<id>` | Guardar borrador, pedir orientación y presentar la reflexión |
| Estudiante | `/espacio/student/trayectoria` | Revisar sesiones y confirmar una nueva meta |
| Docente | `/espacio/teacher/seguimiento` | Ver grupos, trayectoria individual, observaciones, incidencias y asistencia |
| Administrador o investigador | `/espacio/admin/programa`, `/espacio/researcher/programa` | Configurar las doce fechas ficticias y actualizar su estado |

Para preparar un conjunto ficticio nuevo, arranca el perfil demo. Usa exclusivamente documentos originales de demostración, matrícula seudonimizada, asignación activa y fechas dentro de un periodo de prueba. El siguiente comando crea un grupo y un material nuevos y ensaya el ciclo por la interfaz real. Preserva grupos, documentos y sesiones anteriores.

```sh
AUSUBEL_SCREENSHOT_DIR=.local/sustentacion \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q tests/test_phase4_browser.py
```

Para presentar el flujo manualmente, entra con la cuenta de estudiante de demo, elige el grupo generado y crea una meta sobre el ciclo del agua. Desde el espacio de aprendizaje, programa la sesión y confirma la planificación. Abre la ficha autorizada. Pregunta «¿Cómo se evaporan y condensan el agua y el vapor para formar nubes?», abre su referencia y pide una pista. Marca una submeta y cierra la ejecución. Abre autorreflexión, guarda un borrador y recarga. Presenta la ficha, consulta el resumen y confirma una meta nueva desde Mi trayectoria. Si compartes la ficha y solicitas apoyo, termina con la cuenta docente en Seguimiento académico, selecciona el grupo y abre la trayectoria de ese código. El laboratorio permite preparar los modelos antes de la presentación y el temporizador usa los ajustes del perfil demo.

Usa una copia autenticada para conservar datos antes de un ensayo. La restauración de comprobación usa un contenedor desechable sin red, una base temporal y almacenamiento temporal. Mantén las claves de campos y copias de respaldo separadas de los archivos cifrados.

```sh
uv run --no-project scripts/protected-backup.py demo create
uv run --no-project scripts/protected-backup.py demo verify .local/backups/demo/<archivo>.ausubel-aes
```

La [bitácora](docs/PROGRESS.md) enlaza resultados y capturas. El [plan de pruebas](docs/TEST_PLAN.md) conserva la correspondencia entre CF y CP.

### API de la fase 4

Prefijo `/api/study`, excepto la preparación del tutor. Consulta tipos y parámetros en [OpenAPI](http://localhost:4280/api/openapi.json).

| Método y recurso | Uso |
|---|---|
| `GET, PUT /sessions/{id}/reflection` | Consultar ficha y guardar borrador con revisión |
| `POST /sessions/{id}/reflection/{open,submit,guidance}` | Abrir, presentar y pedir una pregunta metacognitiva |
| `POST /sessions/{id}/materials/{version}` | Registrar consulta deliberada de material autorizado |
| `GET /trajectory` · `POST /sessions/{id}/next-goal` | Consultar historial y crear una meta confirmada |
| `GET /teacher/overview` · `GET /teacher/sections/{id}/overview` | Grupos asignados y seguimiento por sección |
| `GET /teacher/sections/{id}/students/{student}/timeline` | Detalle individual auditado |
| `POST /teacher/sessions/{id}/{observations,incidents}` | Añadir observación o incidencia |
| `PUT /teacher/sessions/{id}/observations/{note}` · `PUT /teacher/sessions/{id}/support` | Revisar observación propia o gestionar apoyo |
| `GET, POST /programs` · `GET /programs/options` · `GET /programs/{id}` | Crear y consultar programas sintéticos |
| `PUT /programs/{id}/{calendar,state}` · `PUT /programs/{id}/slots/{number}/state` | Guardar calendario de doce fechas y revisar estados |
| `POST /programs/sessions/{id}/exceptions` | Registrar excepción de demostración sin cambiar fases |
| `GET /teacher/sections/{id}/calendar` · `GET /teacher/slots/{slot}/attendance` | Ver calendario, revisión e indicador de asistencia |
| `PUT /teacher/slots/{slot}/attendance/{student}` | Registrar revisión y procedencia de asistencia |
| `POST /api/tutor/lab/preheat` | Preparar Ollama bajo control de capacidad |

## Fase 5 · Centro de Investigación

Usa [el centro en HTTP](http://localhost:4280/espacio/researcher/investigacion) o [la prueba HTTPS](https://localhost:4443/espacio/researcher/investigacion). El administrador también accede desde `/espacio/admin/investigacion`. El estudiante consulta sus asignaciones en `/espacio/student/cuestionarios`.

Las migraciones `20261130_0007` y `20261130_0008` se aplican en el arranque habitual. Tras actualizar código, recompila ambos perfiles desde la raíz.

```sh
python3 scripts/phase4-keys.py
docker compose --profile demo up -d --build --wait
docker compose --env-file .local/institutional.env --profile institutional up -d --build --wait
```

Para construir el escenario completo de demostración, ejecuta el ensayo con la fixture ampliada. El procedimiento agrega datos sintéticos a un estudio nuevo y conserva los datos anteriores. Cada aplicación y exportación queda registrada.

```sh
AUSUBEL_RESEARCH_FULL_FIXTURE=1 AUSUBEL_RESEARCH_EVIDENCE=.local/qa-phase5/demo \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q tests/test_research_workflow.py
```

| API bajo `/api/research` | Uso |
|---|---|
| `/options`, `/studies`, `/studies/{sid}` | Configuración, catálogo de recursos y resumen |
| `/studies/{sid}/state`, `/access`, `/audit` bajo el estudio | Etapas, permisos y auditoría |
| `/studies/{sid}/authorization`, `/cohorts/{cid}/participants` bajo el estudio | Autorización institucional y delegación por participante |
| `/studies/{sid}/instruments`, `/versions/{vid}` bajo el estudio | Instrumentos y versiones |
| `/studies/{sid}/versions/{vid}/experts` | Asignación, calificaciones y V de Aiken |
| `/studies/{sid}/cohorts/{cid}/applications` | Administración, avance, incidencias y estado por aplicación |
| `/questionnaires`, `/questionnaires/{aid}`, `/questionnaires/{aid}/submit` | Asignaciones, consulta, borrador y envío personal |
| `/studies/{sid}/cohorts/{cid}/pilot`, `/matrix`, `/exports` bajo la cohorte | Alfa, elegibilidad y CSV |
| `/studies/{sid}/technical` | CP, latencia y TCRF |

El contrato de métodos, tipos y seguridad se consulta en [OpenAPI](http://localhost:4280/api/openapi.json). El [protocolo](docs/RESEARCH_PROTOCOL.md) describe habilitación y análisis. Consulta [instrumentos](docs/INSTRUMENTS.md), [puntuación](docs/SCORING.md) y [diccionario de datos](docs/DATA_DICTIONARY.md). Los resultados de demostración quedan identificados como sintéticos.

Para ensayar el cuestionario manualmente, crea un estudio de demostración, una cohorte y una versión sintética publicada para revisión. Vincula un código de investigación a una cuenta estudiantil ficticia matriculada en el grupo. Registra las tres autorizaciones ficticias, activa la participación y abre una aplicación de tipo Demostración para esa cuenta. Desde Cuestionarios podrás comprobar el guardado, recarga y envío. Para recorrer el protocolo completo O1 → X → O2, usa la fixture ampliada y consulta el estudio «Demostración científica» desde el Centro de Investigación.

## Fase 6 · Laboratorio estadístico e informes

Accede al laboratorio en [HTTP](http://localhost:4280/espacio/researcher/estadistica) o [HTTPS](https://localhost:4443/espacio/researcher/estadistica) con la cuenta `DEMO-INV`. La migración `20261130_0009` crea `research_statistical_runs` y `research_statistical_reviews` para almacenar ejecuciones congeladas e informes reproducibles, y `20261130_0010` sella las conversaciones del tutor con AES-256-GCM (candidato `1.0.0-rc.1`).

## Fase 7 — Estabilización, seguridad, optimización y entrega (`1.0.0-rc.1`)

- **Frontend:** actualizado a **Angular 21 LTS** en `chore/angular-21` e integrado en `main` (`0` vulnerabilidades `npm`, `47/47` comprobaciones UX/accesibilidad en escritorio y móvil).
- **Tutor y concurrencia:** cola local FIFO acotada (`2` activas, `6` en espera, `20 s`), eventos SSE reales y precalentamiento controlado (`GET /api/health/tutor`, `POST /api/health/preheat`) desde el panel administrativo.
- **Seguridad y continuidad:** migración histórica AES-256-GCM sobre conversaciones, anillos de claves versionados (`scripts/phase4-keys.py`), retención técnica en vista previa (`scripts/retention.py`) y respaldo consolidado con Qdrant + PostgreSQL (`scripts/protected-backup.py`).
- **Operación y sustentación:** comandos reproducibles en [`Makefile`](Makefile), verificación de requisitos (`scripts/preflight.py`), escenarios `A`–`D` (`scripts/demo-scenarios.py`) y modo sustentación exclusivo para demo (`make sustentacion`).
- **Documentación y manuales:** [`FINAL_VALIDATION.md`](docs/FINAL_VALIDATION.md), [`RELEASE_NOTES.md`](docs/RELEASE_NOTES.md), [`SECURITY_REVIEW.md`](docs/SECURITY_REVIEW.md), [`DEPLOYMENT_READINESS.md`](docs/DEPLOYMENT_READINESS.md), [`KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md), [`HANDOVER.md`](docs/HANDOVER.md), [`PEDAGOGICAL_VALIDATION.md`](docs/PEDAGOGICAL_VALIDATION.md) y seis manuales en Markdown y PDF (`docs/MANUAL_*.md` / `.pdf`).

| API bajo `/api/research/studies/{sid}/cohorts/{cid}/analysis` | Uso |
|---|---|
| `GET /preview` | Flujo de depuración sin duplicación, versiones y evidencia técnica disponible |
| `GET, POST /runs` · `GET /runs/{rid}` | Historial, congelación determinista de una ejecución y consulta verificada |
| `POST /runs/{rid}/review` | Registro de revisión metodológica (`reviewed` / `changes_requested`) |
| `POST /runs/{rid}/download` | Descarga auditada en memoria (`pdf`, `zip`, `json`) con `Cache-Control: no-store` |

Para importar la evidencia técnica local medida en fases previas y ejecutar las pruebas estadísticas (`AE-01`..`AE-16`):

```sh
uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  python scripts/import-phase6-technical.py <study_id>
uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q --tb=short tests/test_statistical_engine.py tests/test_statistical_lab.py tests/test_statistical_browser.py
```

Consulta [Análisis estadístico](docs/STATISTICAL_ANALYSIS.md), [Validación estadística](docs/STATISTICAL_VALIDATION.md), [Informes](docs/REPORTS.md), [Reproducibilidad](docs/REPRODUCIBILITY.md) y la [bitácora de avance](docs/PROGRESS.md).
