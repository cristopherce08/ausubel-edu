# Alcance de Ausubel Edu

Ausubel Edu apoya el aprendizaje autorregulado de estudiantes de secundaria de la I. E. P. David Paul Ausubel, en Piura, Perú. El proyecto universitario evaluará la intervención en cuarto año de secundaria.

## Alcance comprobable de la primera fase

| Componente | Resultado esperado |
|---|---|
| Entorno | PostgreSQL, Qdrant, Angular y FastAPI mediante Compose. Ollama nativo con modelos locales configurables. |
| Acceso | Cuatro cuentas ficticias con código y contraseña. Sesión revocable y autorización del servidor. |
| Interfaz | Ingreso personalizado y espacios iniciales para estudiante, docente, investigador y administrador. |
| Operación | Migración reproducible, diagnóstico de servicios, HTTPS local y documentación técnica. |

## Funciones por rol

| Rol | Alcance funcional posterior |
|---|---|
| Estudiante | Planificar metas, submetas, actividad, materiales y tiempo. Estudiar con el tutor, monitorizar avances, reflexionar y resolver los cuestionarios asignados. |
| Docente | Gestionar materiales, aprobar versiones para RAG, programar sesiones, registrar asistencia y revisar avances e incidencias de sus grupos. |
| Investigador | Configurar intervención y cohortes, gestionar códigos, versionar instrumentos, aplicar O1/O2, gestionar SUS, registrar pruebas y exportar datos. |
| Administrador | Gestionar accesos, roles, catálogos e identidad institucional. Consultar auditoría, servicios, configuración y copias de seguridad. |

## Sesión autorregulada

| Fase | Tiempo experimental | Registro requerido |
|---|---:|---|
| Planificación | 10 min | Meta, submetas, actividad, tiempo previsto, estrategia y material. |
| Ejecución y monitoreo | 25 min | Tiempo efectivo, progreso, dificultades observables, consultas, pistas, respuestas de comprensión y recordatorios. |
| Autorreflexión | 10 min | Meta alcanzada, dificultades, estrategia utilizada, autoevaluación y ajustes para la próxima sesión. |

El servidor controlará las transiciones. Antes de ejecutar una sesión experimental, la planificación debe estar completa. El sistema conservará las fases, pausas justificadas y ajustes accesibles ante una desconexión. Se prevén 12 sesiones en seis semanas, dos por semana. La demostración futura usará tiempos reducidos y almacenamiento propio.

El diseño sigue el ciclo de [Zimmerman (2002)](https://doi.org/10.1207/s15430421tip4102_2).

## Calidad

- Acceso por teclado, etiquetas semánticas, contraste y preferencias de movimiento reducido.
- Control de rol, grupo y recurso. Minimización de datos y auditoría de acciones relevantes.
- Fuentes aprobadas con citas verificables. El tutor orienta con preguntas y pistas graduadas.
- Instrumentos versionados y evidencia real de evaluación. Las metas científicas están en [Investigación](RESEARCH.md).

## Entrega funcional de la fase 2

| Componente | Flujo disponible |
|---|---|
| Gestión académica | Periodos, niveles, grados, secciones, asignaturas, cursos por grado y grupo, unidades, temas y asignaciones. Cada catálogo admite edición y desactivación. |
| Accesos | Alta de cuentas con código aleatorio, cambios de rol cuando son compatibles con su historial, activación y restablecimiento que revoca sesiones. |
| Planificador | Meta con contexto, horario de Perú, estrategia, recursos, criterio, submetas ordenadas, estado, filtros semanales e historial propio. |
| Biblioteca | Ingreso privado de PDF/DOCX, revisión docente del texto, aprobación, versionado y trabajos persistidos de indexación y retiro. |
| Laboratorio RAG | Búsqueda real por alcance, referencias verificadas y mediciones de extracción, procesamiento y recuperación. |

El acceso continúa limitado a cuentas ficticias. El planificador aporta la planificación previa del ciclo. El reloj experimental y las transiciones de ejecución y autorreflexión quedan para el siguiente bloque.

## Entrega de la fase 3

- Programar desde una meta propia, confirmar el plan y entrar a ejecución. Poder pausar con motivo, recuperar el estado y cerrar la fase en autorreflexión pendiente.
- El tutor parte de la meta, el paso activo, los intentos y el contexto curricular vigente. Las pistas tienen cuatro niveles y permiten seleccionar uno explícitamente.
- La respuesta publicada incluye una pregunta guía y fuentes verificables si hay evidencia. La salida se valida antes de mostrarse al estudiante.
- El seguimiento distingue tiempo de reloj, actividad detectable, ausencia de interacción y pausas. Cuenta consultas, pistas y comprobaciones de comprensión. El estudiante puede aceptar o descartar recordatorios.
- Los docentes acceden a indicadores de los cursos asignados. Administrador e investigador tienen un laboratorio independiente con configuraciones, fragmentos, métricas y rúbrica.

## Entrega del Sprint 3

| Capacidad | Comportamiento verificable |
|---|---|
| Ficha de autorreflexión | Datos observados de la sesión, siete respuestas breves, tres escalas, borrador privado y recuperación bajo la misma cuenta. |
| Cierre y continuidad | Cierre transaccional e idempotente, resumen persistido y meta futura confirmada por el estudiante. |
| Tutor durante la reflexión | Preguntas metacognitivas deterministas y consultas curriculares separadas con RAG y citas. |
| Seguimiento docente | Filtrado por grupo, asignatura y fase. Trayectoria seudonimizada, observaciones revisables y registro de incidencias. |
| Consentimiento para compartir | El estudiante decide si comparte la ficha presentada. Puede solicitar acompañamiento conservando privada su reflexión. |
| Programa sintético | Doce fechas, dos por semana en seis semanas consecutivas, cuarto de secundaria y materiales aprobados. |
| Asistencia | Revisión explícita con evidencia, estado y autor. Indicador descriptivo de 10 de 12, sin exclusión automática. |
| Seguridad | Origen y permiso por recurso, auditoría, TLS de prueba, Argon2id, cifrado autenticado de campos nuevos y ensayo de restauración. |

## Centro de Investigación

El investigador gestiona protocolo, accesos por estudio y cohorte, versiones, autorizaciones, juicio y aplicaciones. El estudiante responde su asignación sin puntuaciones ni ayuda del tutor durante O1 y O2. La fase incluye puntuación determinista, alfa descriptivo, matriz de pares, registro técnico y CSV auditados. Los recorridos completos usan cuentas ficticias. Los participantes reales y el análisis inferencial quedan sujetos a aprobación y al siguiente bloque. [Protocolo operativo](RESEARCH_PROTOCOL.md)
