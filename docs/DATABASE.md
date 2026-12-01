# Modelo de datos

La primera migración creó autenticación y auditoría. La revisión `20261129_0002` añade el catálogo académico, la planificación y la biblioteca. El dominio experimental se incorpora después. PostgreSQL conserva la integridad y el estado de revisión. El índice vectorial de Qdrant deriva de las versiones aprobadas.

## Esquema implementado

```mermaid
erDiagram
    ROLES ||--o{ ROLE_PERMISSIONS : concede
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : agrupa
    ROLES ||--o{ USER_ACCOUNTS : asigna
    USER_ACCOUNTS ||--o{ AUTH_SESSIONS : inicia
    USER_ACCOUNTS o|--o{ AUDIT_EVENTS : genera
    ROLES {
        string key PK
    }
    PERMISSIONS {
        string key PK
    }
    ROLE_PERMISSIONS {
        string role_key PK, FK
        string permission_key PK, FK
    }
    USER_ACCOUNTS {
        uuid id PK
        string code UK
        string role_key FK
        string password_hash
        boolean is_demo
        boolean is_active
    }
    AUTH_SESSIONS {
        string token_hash PK
        uuid user_id FK
        datetime expires_at
    }
    AUDIT_EVENTS {
        int id PK
        uuid actor_id FK
        datetime occurred_at
        string event
    }
    LOGIN_THROTTLES {
        string bucket PK
        datetime window_start
        int attempts
    }
```

La cuenta tiene un rol inicial. Los permisos se relacionan por clave compuesta. Los códigos son únicos y en mayúscula. Los índices cubren rol, expiración, usuario y consultas de auditoría. La auditoría admite eventos sin actor y conserva la operación si se elimina la cuenta. Los límites de acceso agrupan códigos en un número fijo de cubetas para evitar crecimiento sin límite.

## Diagrama experimental previsto

```mermaid
erDiagram
    INSTITUTION_SETTINGS ||--o{ GRADES : configura
    GRADES ||--o{ SECTIONS : agrupa
    USER_ACCOUNTS ||--o| STUDENTS : representa
    USER_ACCOUNTS ||--o| TEACHERS : representa
    SECTIONS ||--o{ STUDENTS : contiene
    SECTIONS ||--o{ TEACHING_ASSIGNMENTS : alcance
    TEACHERS ||--o{ TEACHING_ASSIGNMENTS : imparte
    SUBJECTS ||--o{ TEACHING_ASSIGNMENTS : asigna
    SUBJECTS ||--o{ UNITS : organiza
    GRADES ||--o{ UNITS : contextualiza
    UNITS ||--o{ TOPICS : contiene
    TOPICS ||--o{ MATERIALS : contextualiza
    MATERIALS ||--o{ MATERIAL_VERSIONS : versiona
    TEACHERS o|--o{ MATERIAL_VERSIONS : revisa
    MATERIAL_VERSIONS ||--o{ FRAGMENTS : contiene

    STUDENTS ||--o{ PARTICIPANTS : vincula
    COHORTS ||--o{ PARTICIPANTS : incluye
    PARTICIPANTS ||--o{ AUTHORIZATIONS : acredita
    COHORTS ||--o{ SCHEDULED_SESSIONS : programa
    TOPICS ||--o{ SCHEDULED_SESSIONS : contextualiza
    SCHEDULED_SESSIONS ||--o{ STUDY_SESSIONS : origina
    PARTICIPANTS ||--o{ STUDY_SESSIONS : participa
    PARTICIPANTS ||--o{ ATTENDANCE : registra
    SCHEDULED_SESSIONS ||--o{ ATTENDANCE : registra
    STUDY_SESSIONS ||--o{ SESSION_TRANSITIONS : registra
    STUDY_SESSIONS ||--o| STUDY_GOALS : planifica
    STUDY_GOALS ||--o{ SUBGOALS : desglosa
    STUDY_SESSIONS ||--o{ MONITORING_ENTRIES : registra
    STUDY_SESSIONS ||--o{ CONVERSATIONS : agrupa
    CONVERSATIONS ||--o{ MESSAGES : contiene
    MESSAGES ||--o{ MESSAGE_SOURCES : cita
    FRAGMENTS ||--o{ MESSAGE_SOURCES : referencia
    MESSAGES ||--o{ HINTS : orienta
    STUDY_SESSIONS ||--o| REFLECTIONS : concluye
    STUDY_SESSIONS o|--o{ TECH_METRICS : contextualiza

    INSTRUMENTS ||--o{ INSTRUMENT_VERSIONS : versiona
    INSTRUMENT_VERSIONS ||--o{ ITEMS : define
    INSTRUMENT_VERSIONS ||--o{ EXPERT_RATINGS : evalua
    ITEMS ||--o{ EXPERT_RATINGS : recibe
    INSTRUMENT_VERSIONS ||--o{ APPLICATIONS : aplica
    PARTICIPANTS ||--o{ APPLICATIONS : responde
    APPLICATIONS ||--o{ ANSWERS : contiene
    ITEMS ||--o{ ANSWERS : puntua
    FUNCTIONAL_TESTS ||--o{ FUNCTIONAL_RUNS : evidencia
```

## Integridad prevista

- Usar claves foráneas compuestas donde deban coincidir cohorte, sesión o versión de instrumento. Una asistencia y una sesión individual por participante y sesión programada. Una respuesta por ítem y aplicación.
- Mantener códigos de participante seudonimizados con unicidad por cohorte. Guardar constancia mínima de consentimiento, asentimiento y autorización con vigencia, estado, versión y registro de revocación.
- Identificar versiones curriculares con número y digest. Los fragmentos conservan ordinal y localizador del documento. El índice contiene identificadores, metadatos de alcance y vectores.
- Guardar los estados y duraciones de la sesión como eventos persistidos. Los puntajes se calculan a partir de respuestas y reglas de su versión de instrumento.
- Mantener separados demo, piloto y experimento, incluso en las exportaciones. Evitar el texto conversacional libre por defecto. El modelo de mensajes admite tipo pedagógico, origen y citas con los campos estrictamente necesarios.

## Relaciones de la fase 2

```mermaid
erDiagram
    EDUCATION_LEVELS ||--o{ GRADES : agrupa
    ACADEMIC_PERIODS ||--o{ SECTIONS : ofrece
    GRADES ||--o{ SECTIONS : define
    GRADES ||--o{ GRADE_SUBJECTS : incluye
    SUBJECTS ||--o{ GRADE_SUBJECTS : aplica
    SECTIONS ||--o{ COURSE_OFFERINGS : ofrece
    GRADE_SUBJECTS ||--o{ COURSE_OFFERINGS : vincula
    GRADE_SUBJECTS ||--o{ UNITS : organiza
    UNITS ||--o{ TOPICS : contiene
    SECTIONS ||--o{ ENROLLMENTS : matricula
    USER_ACCOUNTS ||--o{ ENROLLMENTS : estudiante
    COURSE_OFFERINGS ||--o{ TEACHING_ASSIGNMENTS : asigna
    USER_ACCOUNTS ||--o{ TEACHING_ASSIGNMENTS : docente
    USER_ACCOUNTS ||--o{ STUDY_GOALS : planifica
    COURSE_OFFERINGS ||--o{ STUDY_GOALS : contextualiza
    STUDY_GOALS ||--o{ STUDY_SUBGOALS : ordena
    STUDY_GOALS ||--o{ GOAL_REVISIONS : conserva
    UNITS ||--o{ MATERIALS : contextualiza
    TOPICS o|--o{ MATERIALS : precisa
    MATERIALS ||--o{ MATERIAL_VERSIONS : versiona
    USER_ACCOUNTS ||--o{ MATERIAL_VERSIONS : carga
    MATERIAL_VERSIONS ||--o{ MATERIAL_FRAGMENTS : indexa
    GRADE_SUBJECTS ||--o{ RETRIEVAL_METRICS : agrupa
```

La asignatura y el grado definen un currículo reutilizable por sección. Las claves compuestas impiden vincular un currículo de un grado con una sección de otro. El índice parcial garantiza una matrícula activa por estudiante y periodo. Se conserva la matrícula anterior al trasladar un estudiante.

Cada meta conserva su propietario y curso. Las ediciones incrementan una revisión, mantienen el orden de submetas y guardan una copia histórica. Una edición concurrente con una revisión obsoleta recibe 409. Las futuras sesiones pueden vincularse a una meta y su revisión.

El material tiene versiones numeradas y SHA-256 único en su entorno. Cada versión conserva aprobación, responsable, texto extraído, estado técnico, reintentos y mediciones. Se archivan versiones remplazadas y se retiran sus fragmentos del índice. Las consultas de laboratorio guardan únicamente tiempos, alcance, estado de carga, cantidad y código de error.

## Aprendizaje y tutoría

```mermaid
erDiagram
    STUDY_GOALS ||--o{ LEARNING_SESSIONS : programa
    GOAL_REVISIONS ||--o{ LEARNING_SESSIONS : fundamenta
    COURSE_OFFERINGS ||--o{ LEARNING_SESSIONS : contextualiza
    LEARNING_SESSIONS ||--o{ LEARNING_EVENTS : registra
    LEARNING_SESSIONS ||--o{ LEARNING_ALERTS : presenta
    LEARNING_SESSIONS o|--o| TUTOR_CONVERSATIONS : acompana
    USER_ACCOUNTS o|--o| TUTOR_CONVERSATIONS : opera_laboratorio
    TUTOR_CONVERSATIONS ||--o{ TUTOR_TURNS : contiene
    TUTOR_PROMPT_VERSIONS ||--o{ TUTOR_TURNS : versiona
    TUTOR_TURNS ||--o{ TUTOR_TURN_SOURCES : cita
    MATERIAL_VERSIONS ||--o{ TUTOR_TURN_SOURCES : documenta
    TUTOR_TURNS ||--o| LEARNING_UNDERSTANDING : registra
    TUTOR_TURNS ||--o| TUTOR_GENERATION_METRICS : mide
    TUTOR_TURNS ||--o| TUTOR_LAB_EVALUATIONS : califica
```

La revisión `20261129_0003` crea diez tablas y tres permisos. Usa una sola sesión activa por estudiante y un identificador de operación para cada evento. La conversación agrupa pares de consulta y respuesta. Una conversación pertenece a una sesión o a un operador de laboratorio. El vínculo a una revisión evita duplicar el plan y permite ver qué se confirmó. Las actualizaciones de progreso se reflejan en las submetas existentes y añaden una revisión al plan.

La fuente conserva la versión autorizada, el fragmento y su localizador. El índice puede regenerar identificadores de fragmentos, por lo que la cita histórica mantiene el UUID sin impedir la desindexación. La disponibilidad de la versión se comprueba al mostrarla. La revisión `20261130_0004` registra la huella de una segunda versión del prompt.

## Cierre pedagógico y calendario

La revisión `20261130_0005` agrega once tablas, amplía el estado de sesión y concede `study:program` a administrador e investigador. La revisión `20261130_0006` registra la huella del prompt de la fase 4. La ficha conserva una sola fila por sesión. El resumen registra hechos del sistema, versión de planificación y tiempos congelados. Las respuestas se almacenan cifradas. La continuidad referencia el resumen y la meta creada con confirmación. Las notas docentes y revisiones de asistencia son históricas y conservan su autoría.

```mermaid
erDiagram
  LEARNING_SESSIONS ||--o| STUDY_REFLECTIONS : abre
  STUDY_REFLECTIONS ||--o| LEARNING_SUMMARIES : presenta
  LEARNING_SUMMARIES ||--o| LEARNING_SUPPORT_REQUESTS : solicita
  LEARNING_SUMMARIES ||--o{ LEARNING_GOAL_CONTINUITY : orienta
  STUDY_GOALS ||--o| LEARNING_GOAL_CONTINUITY : confirma
  LEARNING_SESSIONS ||--o{ LEARNING_MATERIAL_CONSULTATIONS : registra
  MATERIAL_VERSIONS ||--o{ LEARNING_MATERIAL_CONSULTATIONS : identifica
  LEARNING_SESSIONS ||--o{ LEARNING_TEACHER_NOTES : recibe
  LEARNING_TEACHER_NOTES ||--|{ LEARNING_TEACHER_NOTE_REVISIONS : versiona
  LEARNING_SESSIONS ||--o{ LEARNING_PROTOCOL_INCIDENTS : documenta
  SECTIONS ||--o{ INTERVENTION_PROGRAMS : delimita
  INTERVENTION_PROGRAMS ||--o{ INTERVENTION_SLOTS : programa
  INTERVENTION_SLOTS ||--o{ INTERVENTION_ATTENDANCE_REVIEWS : verifica
  USER_ACCOUNTS ||--o{ INTERVENTION_ATTENDANCE_REVIEWS : identifica
  LEARNING_SESSIONS o|--o{ INTERVENTION_ATTENDANCE_REVIEWS : aporta
```

Los índices de sesión y oferta, las claves de revisiones y las restricciones de estados y fechas sostienen la autorización y la integridad. La evidencia vinculada de asistencia es opcional cuando el docente consigna evidencia externa al sistema. Su registro no modifica la fase ni los tiempos de la sesión.

## Investigación implementada

Las migraciones `20261130_0007` y `20261130_0008` agregan el centro científico. La definición versionada contiene reactivos, criterios, opciones, escalas, instrucciones y parámetros de puntuación. La huella fija el contenido desde revisión, con un disparador PostgreSQL de inmutabilidad. El reactivo adquiere un identificador UUID reproducible por versión y posición. Una asignación representa también el registro de respuesta. El cifrado autenticado cubre respuestas, resultados, referencias de autorización, juicios e incidencias.

```mermaid
erDiagram
  RESEARCH_STUDIES ||--o{ RESEARCH_STUDY_ACCESS : delega
  RESEARCH_STUDIES ||--o{ RESEARCH_COHORTS : agrupa
  INTERVENTION_PROGRAMS o|--o| RESEARCH_STUDIES : programa
  RESEARCH_COHORTS ||--o{ RESEARCH_PARTICIPANTS : contiene
  USER_ACCOUNTS o|--o| RESEARCH_PARTICIPANTS : vincula
  RESEARCH_STUDIES ||--o{ RESEARCH_AUTHORIZATIONS : registra
  RESEARCH_PARTICIPANTS o|--o{ RESEARCH_AUTHORIZATIONS : autoriza
  RESEARCH_STUDIES ||--o{ RESEARCH_INSTRUMENTS : cataloga
  RESEARCH_INSTRUMENTS ||--o{ RESEARCH_VERSIONS : versiona
  RESEARCH_VERSIONS ||--o{ RESEARCH_EXPERTS : asigna
  RESEARCH_EXPERTS ||--o| RESEARCH_EXPERT_REVIEWS : revisa
  RESEARCH_COHORTS ||--o{ RESEARCH_APPLICATIONS : administra
  RESEARCH_VERSIONS ||--o{ RESEARCH_APPLICATIONS : fija
  RESEARCH_APPLICATIONS ||--o{ RESEARCH_RESPONSES : asigna
  RESEARCH_APPLICATIONS ||--o{ RESEARCH_APPLICATION_INCIDENTS : documenta
  RESEARCH_PARTICIPANTS ||--o{ RESEARCH_RESPONSES : responde
  RESEARCH_PARTICIPANTS ||--o{ RESEARCH_INCLUSION_DECISIONS : documenta
  RESEARCH_STUDIES ||--o{ RESEARCH_EVENTS : audita
  RESEARCH_STUDIES ||--o{ RESEARCH_TECHNICAL_RECORDS : evalua
```

Las claves compuestas de la respuesta incluyen cohorte para la aplicación y el participante. El único registro activo de cada tipo por cohorte se hace cumplir con un índice parcial. El historial de anulaciones conserva sus filas. El resultado se guarda en el registro de respuesta con la versión de fórmula. Una exportación registra evento científico con actor, cohorte, propósito, fecha y total de filas.

## Laboratorio estadístico y reproducibilidad

La migración `20261130_0009` añade dos entidades para congelar ejecuciones reproducibles sin duplicar reactivos en nuevas tablas de respuestas:

```mermaid
erDiagram
  RESEARCH_COHORTS ||--o{ RESEARCH_STATISTICAL_RUNS : analiza
  USER_ACCOUNTS ||--o{ RESEARCH_STATISTICAL_RUNS : ejecuta
  RESEARCH_STATISTICAL_RUNS ||--o{ RESEARCH_STATISTICAL_REVIEWS : revisa
  USER_ACCOUNTS ||--o{ RESEARCH_STATISTICAL_REVIEWS : registra
```

- `research_statistical_runs`: identifica `study_id`, `cohort_id` (FK compuesta hacia `research_cohorts`), `actor_id`, `profile` (`demo` o `institutional`), `dataset_sha256` (`^[a-f0-9]{64}$`), `engine_sha256`, `engine_version`, `libraries` y `options` (`JSONB`), junto con cuatro cargas binarias cifradas con AES-256-GCM (`snapshot`, `result`, `engine_source`, `report`) e índices sobre `study_id` y `cohort_id`.
- `research_statistical_reviews`: registra revisiones metodológicas (`reviewed` o `changes_requested`) vinculadas a `run_id` y `actor_id`, con referencia cifrada en `evidence` y fecha `reviewed_at`.

## Migración `20261130_0010` (Fase 7)

La migración `20261130_0010_proteccion_historica_conversaciones` añade protección histórica AES-256-GCM sobre conversaciones del tutor manteniendo compatibilidad de lectura durante transición idempotente (`app/tutor/protection.py`):

- **`tutor_turns`**: incorpora `payload` (`bytea`, carga JSON cifrada con `{question, answer, guiding_question}` bajo propósito `tutor_turn` y sobre versionado `AK2`) y `has_check` (`boolean`, `server_default=false`, preservando consultas de existencia de pregunta guía para comprobaciones sin descifrar el texto). Tras validar la migración histórica idempotente, las columnas en claro `question`, `answer` y `guiding_question` se limpian a `NULL`.
- **`tutor_turn_sources`**: incorpora `payload` (`bytea`, carga `{lab_excerpt}` cifrada bajo propósito `tutor_turn_source`) y limpia `lab_excerpt` a `NULL` una vez verificado.
