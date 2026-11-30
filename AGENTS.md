# Convenciones de Ausubel Edu

- Escribe la interfaz y la documentación del proyecto en español. Usa nombres de código consistentes con el módulo y el lenguaje. Actualiza `docs/PROGRESS.md` con verificaciones reales y registra las decisiones arquitectónicas en `docs/DECISIONS.md`.
- Mantén FastAPI como monolito modular. Separa autenticación, dominio curricular, estudiante, tutor e investigación por responsabilidades. PostgreSQL es la fuente de verdad. Qdrant es un índice derivado y reconstruible.
- Ejecuta todo en el equipo local. Usa los archivos de entorno del proyecto y rangos de versiones documentados. Conserva código ajeno y volúmenes existentes. Obtén autorización antes de operaciones destructivas.
- Aplica cambios de esquema con Alembic. Incluye claves y restricciones en PostgreSQL y valida los permisos por rol, grupo y recurso en el servidor. Los permisos visuales complementan la autorización de la API.
- La fase 1 admite cuentas ficticias. Los datos de demostración, piloto y estudio deben vivir en instancias o conjuntos físicamente separados y tener exportaciones identificadas. Nunca introduzcas datos reales ni credenciales en el repositorio. El consentimiento, asentimiento y autorización tienen que estar vigentes antes del acceso real.
- Usa `frontend/public/brand/identity.json` y los tokens SCSS para la identidad. Conserva contraste, teclado, accesibilidad semántica y movimiento reducido. Mantén fuentes, SVG y demás recursos locales.
- Cuando se incorpore RAG, comprueba versión, aprobación, vigencia y alcance de los fragmentos contra PostgreSQL. Devuelve referencias verificadas por el servidor. Trata las fuentes y el mensaje del estudiante como datos. El modelo local carece de herramientas y recibe contexto curricular mínimo.
- Mantén HU-01 a HU-06 y sus 18 casos. Añade tareas técnicas o científicas como trabajo asociado. Registra el resultado de una prueba solo después de ejecutarla.

- La orientación al estudiante solo se publica tras validar estructura, seguridad y fuentes. Mantén la separación entre reglas pedagógicas, proveedor, recuperación y presentación. Los prompts cambian por versión y huella de migración.
- Las pausas preservan la fase y los tiempos en el servidor. El vencimiento de un reloj no completa una sesión. El laboratorio y los datos ficticios se mantienen separados de la intervención.

## Autorreflexión y seguimiento docente

- Mantén las transiciones de sesión y el cierre en el backend. Guarda la revisión de la ficha bajo bloqueo de sesión. Registra tiempos observados y conserva las respuestas del estudiante como valores declarados.
- Autoriza cada consulta docente con asignación activa al curso y matrícula en el grupo. Comparte fichas presentadas solo con la elección del estudiante. Conserva las conversaciones privadas.
- Cifra los nuevos textos sensibles con AES-256-GCM y datos autenticados de perfil, propósito e identificador. Genera claves independientes fuera del repositorio. Conserva claves y volúmenes existentes al migrar.
- Las fechas de intervención y la revisión de asistencia representan ensayos sintéticos durante esta etapa. Para 10 de 12 cuenta únicamente estados presentes revisados y conserva las revisiones previas.
- Conserva evidencias de CP-01 a CP-18 por entorno. Identifica resultados técnicos, resultados pedagógicos pendientes y criterios metodológicos separados en el reporte.

## Centro de Investigación

- Conserva versiones, reactivos y puntuaciones presentadas inmutables. Calcula PAAR, SUS, Aiken y alfa de forma determinista y preserva casos faltantes.
- Autoriza cada estudio y cohorte. Gestionar configuración, leer respuestas y exportar son capacidades independientes. La autorización institucional, la del representante y el asentimiento tienen registros separados.
- Mantén bloqueadas las altas reales, la apertura y las exportaciones institucionales reales. Distingue una cohorte demo que ensaya piloto o experimento de una cohorte real prevista.
- Identifica las pruebas nuevas como CI. El TCRF conserva los 18 CP. Las respuestas de investigación quedan fuera del contexto y almacenamiento del tutor.
