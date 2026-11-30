# Arquitectura local y modular

Angular consume una sola API FastAPI. Nginx sirve la interfaz y reenvía `/api/` en el mismo origen. PostgreSQL guarda datos y autorización. Qdrant guarda vectores derivados de material curricular. En Apple Silicon, Ollama se ejecuta en el host para aprovechar el acelerador local.

```mermaid
flowchart LR
    B[Navegador local] --> N[Nginx y Angular]
    N --> A[FastAPI]
    A --> P[(PostgreSQL)]
    A --> Q[(Qdrant)]
    A --> O[Ollama nativo]
```

## Límites de módulos

| Módulo | Responsabilidad |
|---|---|
| Dominio | Asignaturas, unidades y temas. Validación PDF/DOCX, aprobación docente, versionado, extracción, fragmentos y recuperación autorizada. |
| Estudiante | Plan, metas, submetas, monitoreo, tiempo real, pistas, avance, dificultades académicas registradas y reflexión. |
| Tutor pedagógico | Estrategias socráticas, pistas graduadas, andamiaje, feedback, metas y orientación con fuentes. |
| Interfaz y comunicación | Angular, autenticación, protección de datos, accesibilidad, estados visibles y consumo de API. |
| Investigación | Cohortes, consentimientos, instrumentos, aplicaciones, indicadores, análisis y exportaciones. |

La fase 3 incorpora sesiones monitorizadas y el tutor socrático. La fase 4 completa la autorreflexión y el seguimiento sintético. La intervención real queda en el [backlog](BACKLOG.md).

## Ciclo pedagógico previsto

```mermaid
stateDiagram-v2
    [*] --> Planificacion
    Planificacion --> Ejecucion: plan completo y transición autorizada
    Ejecucion --> Autorreflexion: cierre de actividad
    Autorreflexion --> Completada: reflexión completa
    Completada --> [*]
```

Servidor e interfaz recuperan la fase y los tiempos persistidos. Las pausas conservan su motivo. Las transiciones usan bloqueo por sesión e identificador idempotente. La asistencia preliminar representa un inicio registrado en demo. El cierre con ficha se detalla al final de este documento. Los ajustes para la intervención real siguen pendientes.

## Reglas de orientación del tutor

1. Valida la sesión, la fase, la actividad autorizada y el alcance curricular antes de llamar al modelo.
2. Retira del contexto los identificadores y otros datos innecesarios y aplica las reglas de contenido. Genera embeddings en español y recupera en Qdrant por asignatura, grado, unidad y versiones elegibles.
3. Aplica un umbral configurable. Revalida aprobación, alcance y vigencia de los fragmentos contra PostgreSQL, incluso si el índice contiene material retirado.
4. Selecciona la estrategia pedagógica y usa metas y fragmentos de extensión limitada. Separa las reglas del tutor de los fragmentos y la consulta, que se tratan como datos no confiables.
5. Genera una orientación local en Ollama con límite de salida y timeout. Verifica la salida y las referencias contra los fragmentos recuperados. Emite por streaming únicamente contenido validado y vuelve a los mensajes aprobados de derivación cuando falta evidencia o hay una incidencia.
6. Registra indicadores mínimos, latencia hasta la primera orientación validada y tiempo total. Mantén los identificadores de citas en el servidor y no envíes herramientas ni permisos de ejecución al LLM.

La indexación usa un estado persistido por versión y reintentos idempotentes. Un cambio de modelo de embeddings exige una colección compatible y reindexación antes de sustituir el índice anterior. La consulta pedagógica insuficiente orienta al docente. La protección de menores aplica las reglas de [seguridad](SECURITY.md).

## Operación

- Nginx es la única entrada publicada y se vincula a loopback. La red de datos es interna. La API accede a Ollama por el enlace local de Docker Desktop.
- `/api/health/live` verifica que la API responde. `/api/health/ready` consulta PostgreSQL y Qdrant y verifica la disponibilidad de Ollama y el catálogo de modelos. `/api/health/services` exige permiso administrativo.
- Los dos perfiles actuales usan datos ficticios, bases, archivos, índices y credenciales separados. El perfil institucional prueba HTTPS y cookies seguras en loopback.

## Ingestión y recuperación en funcionamiento

```mermaid
flowchart TD
    U[Carga PDF o DOCX] --> V[Validación y huella SHA-256]
    V --> F[(Volumen documental privado)]
    V --> P[(PostgreSQL y estado del trabajo)]
    P --> W[Worker local]
    F --> W
    W --> X[Extracción con localizadores]
    X --> A[Revisión y aprobación docente]
    A --> P
    W --> C[Fragmentos por bloques de texto]
    C --> E[Embeddings en Ollama nativo]
    E --> Q[(Qdrant con similitud coseno)]
    Q --> T[Verificación y estado indexado]
    T --> P
    S[Consulta de laboratorio] --> L[Permisos y contexto en PostgreSQL]
    L --> Q
    Q --> R[Revalidación en PostgreSQL]
    R --> B[Fragmentos y referencias o evidencia insuficiente]
```

La API persiste cada trabajo por versión. El proceso de la misma imagen FastAPI toma una exclusión interna de PostgreSQL, reclama filas con `SKIP LOCKED` y retoma las que quedaron en ejecución. El token del trabajo evita confirmar resultados después de un cambio de estado. Los fallos transitorios tienen hasta tres intentos y la interfaz admite reintento explícito.

La colección identifica perfil y digest del modelo. Su dimensión se comprueba con un embedding real. PostgreSQL decide qué versiones se pueden consultar antes y después de Qdrant. Los filtros incluyen institución, perfil, asignatura por grado, versión y, cuando se eligen, unidad y tema. El texto y el localizador que llegan a la interfaz provienen de la fila verificada en PostgreSQL.

## Máquina de estados implementada

```mermaid
stateDiagram-v2
    [*] --> Programada
    Programada --> Planificacion: Iniciar
    Planificacion --> Ejecucion: Confirmar plan
    Ejecucion --> ReflexionPendiente: Cerrar ejecución
    Programada --> Cancelada
    Planificacion --> Cancelada
    Ejecucion --> Cancelada
    ReflexionPendiente --> Cancelada
    ReflexionPendiente --> Completada: Ficha futura
```

Una pausa conserva la fase activa junto con su motivo y marcas de tiempo. PostgreSQL persiste acumulados y un ancla de tiempo. La interfaz deriva el reloj y recibe muestras del servidor. El tiempo cronológico sigue avanzando mientras una pausa detiene el reloj de fase. Al agotar el presupuesto se detiene la tutoría de ejecución. El estudiante puede cerrar esta fase cuando esté listo.

La demostración tiene valores iniciales de 90, 300 y 60 segundos. El protocolo experimental previsto reserva 600, 1500 y 600 segundos. El acceso experimental queda sujeto a un entorno, permisos y población autorizados.

## Decisión pedagógica

```mermaid
flowchart TD
    A[Consulta o intento] --> S{Reglas educativas y de privacidad}
    S -->|requiere apoyo| D[Orientación breve de seguridad]
    S -->|consulta admisible| C[Meta, paso activo e intentos acotados]
    C --> E[Selección de estrategia y nivel]
    E --> R[Recuperación curricular]
    R -->|sin evidencia suficiente| F[Reformular o consultar al docente]
    R -->|con evidencia| G[Generar y verificar la orientación]
    G --> P[Publicar pregunta y citas verificadas]
```

La estrategia se elige por intención, intento previo, nivel solicitado y secuencia de ayudas. Las comprobaciones registran apreciaciones elegidas por el propio estudiante. La asistencia preliminar señala el inicio registrado de una sesión.

## Secuencia de recuperación y generación

```mermaid
sequenceDiagram
    participant UI as Espacio o laboratorio
    participant API as Tutor FastAPI
    participant PG as PostgreSQL
    participant O as Ollama nativo
    participant Q as Qdrant
    UI->>API: Solicitud idempotente con origen verificado
    API->>PG: Titularidad, fase y permiso curricular
    API-->>UI: Avance SSE
    API->>O: Embedding BGE-M3
    API->>Q: Recuperación por perfil y alcance
    Q-->>API: Identificadores y similitud
    API->>PG: Verificar versiones y fragmentos
    API->>O: Contexto acotado y esquema de orientación
    O-->>API: Fragmentos JSON dentro del servidor
    API->>API: Validación estructural y educativa
    API->>PG: Revalidar referencias y persistir turno
    API-->>UI: Resultado validado y enlaces privados
```

Las etapas SSE informan sobre la consulta. El texto de Qwen se ensambla y valida completo en el servidor. Esto retrasa su presentación hasta comprobar la pregunta y todas las referencias. La cancelación interrumpe la solicitud local y evita publicar una respuesta después de una pausa, expiración o revocación de sesión.

## Ciclo pedagógico y cierre

```mermaid
flowchart LR
  P[Planificación y submetas] --> E[Ejecución, tutor y monitoreo]
  E --> R[Autorreflexión y autoevaluación]
  R --> O[Resumen observado y registro de percepciones]
  O --> C{El estudiante confirma una nueva meta}
  C --> P
  E --> D[Fuentes curriculares autorizadas]
  R --> T[Orientación metacognitiva o consulta curricular]
```

```mermaid
stateDiagram-v2
  [*] --> Programada
  Programada --> Planificacion: iniciar
  Planificacion --> Ejecucion: confirmar plan vigente
  Ejecucion --> Pendiente: registrar cierre de ejecución
  Pendiente --> Autorreflexion: abrir ficha y validar fases
  Autorreflexion --> Autorreflexion: guardar borrador y retomar
  Autorreflexion --> Completada: presentar respuestas válidas
  Programada --> Cancelada
  Planificacion --> Cancelada
  Ejecucion --> Cancelada
  Pendiente --> Cancelada
  Autorreflexion --> Cancelada
  Completada --> [*]
  Cancelada --> [*]
```

La pausa conserva la fase activa en planificación y ejecución. La ficha usa un tiempo orientativo y guarda borradores aun tras superar el tiempo previsto. El cierre congela el resumen y la versión de la meta. La fecha de fin de ejecución se conserva separada del momento de presentación. El servidor valida las transiciones y rechaza un cierre directo desde fases anteriores.

```mermaid
sequenceDiagram
  actor Docente
  participant API
  participant PG as PostgreSQL
  Docente->>API: Consultar grupo o trayectoria
  API->>PG: Verificar matrícula y asignación a la oferta
  PG-->>API: Sesiones, fases y ficha compartida si corresponde
  API->>PG: Registrar auditoría de lectura individual
  API-->>Docente: Estado, tiempos, submetas y solicitudes
  Docente->>API: Registrar revisión, observación o incidencia
  API->>PG: Guardar autoría, evidencia e historial
```

El calendario de demostración y las sesiones individuales se relacionan al registrar evidencia de asistencia. El laboratorio puede precalentar modelos dentro del límite de concurrencia existente. El perfil exploratorio usa la misma recuperación que el perfil enfocado. El cambio afecta la temperatura de generación.

## Persistencia científica

El módulo `app.research` separa catálogo y permisos, aplicaciones, reglas de puntuación y reportes. La intervención y asistencia reutilizan las tablas de fase 4. Cada envío transaccional valida asignación, autorización vigente, huella de versión y revisión de borrador. El bloqueo por estudio serializa cierre, cambios de acceso, retiro y envío. El laboratorio y el Tutor Ausubel mantienen su almacenamiento previo. El único enlace desde el tutor consulta si el estudiante tiene O1 u O2 abierto y pendiente para impedir generar sugerencias durante la administración.
