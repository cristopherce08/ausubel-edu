# Seguridad y privacidad escolar

Los entornos actuales admiten cuentas ficticias generadas por el administrador. Antes de habilitar datos reales, la institución y el equipo de investigación deben completar la autorización institucional, el procedimiento ético y los consentimientos y asentimientos aplicables.

## Controles activos

- Argon2id para contraseñas y tokens de sesión aleatorios con digest persistido y expiración absoluta. Cookie HttpOnly y SameSite Strict. El perfil TLS usa cookie Secure y prefijo `__Host-`.
- Verificación explícita de origen en login y logout, límite global persistente y límite de intentos fallidos por código. Las sesiones se revocan al cerrarlas. FastAPI autoriza cada recurso protegido.
- Auditoría de acceso exitoso, falla de autenticación, cierre de sesión y denegación de permiso. La auditoría usa el identificador interno del actor cuando existe. Los errores de validación de la API omiten entradas y contraseñas.
- PostgreSQL y Qdrant en red interna con la telemetría de Qdrant deshabilitada. Nginx en loopback con política de origen, recursos y frames. Cámara, micrófono y ubicación están deshabilitados para la aplicación. [Configuración de Qdrant](https://qdrant.tech/documentation/guides/usage-statistics/).
- Datos y credenciales separados por perfil. La configuración y las cuentas generadas quedan ignoradas por Git.
- Ollama nativo en loopback con cloud deshabilitada. El diagnóstico consulta disponibilidad y catálogo de modelos sin enviar datos de usuarios.

## Controles de la intervención

- Comprobar vigencia del consentimiento, asentimiento y autorización antes de activar el acceso a participantes.
- Limitar la información al propósito pedagógico y científico. Mantener fuera de la plataforma la correspondencia entre códigos y nombres. Restringir el acceso a esa correspondencia y a los consentimientos originales mediante un proceso institucional.
- Definir plazos de conservación por categorías conforme al protocolo ético, quién puede solicitar o ejecutar la eliminación y cómo se verificará la eliminación de copias. Ejecutar restauraciones de prueba con datos ficticios. Preparar respaldos cifrados y con acceso restringido, clave separada y registro de restauración.
- Revalidar los límites de archivos y el aislamiento antes de procesar documentación institucional real.
- Aplicar reglas pedagógicas revisables y derivación al docente o adulto de confianza ante situaciones preocupantes. Evitar diagnósticos psicológicos, inferencia de atributos sensibles y vigilancia fuera de la plataforma. Los mensajes de derivación y sus pruebas se diseñarán antes de habilitar tutoría a menores.
- Proteger analítica, exportaciones y copias con acceso restringido. Registrar finalidad, fecha, alcance y responsable de las exportaciones. Los datos piloto y experimentales tendrán persistencia independiente y se mantendrán separados de la demo.

## Marco peruano

La Ley N.º 29733 y el reglamento aprobado por el Decreto Supremo N.º 016-2024-JUS forman parte de la revisión institucional. El reglamento aborda el tratamiento de datos de niñas, niños y adolescentes, entre otros, en sus artículos 22 a 25. La institución debe confirmar responsabilidades, información a participantes, bases aplicables, controles, ejercicio de derechos y tratamiento de incidentes. [Reglamento y publicación oficial](https://www.gob.pe/institucion/anpd/normas-legales/6554453-16-2024-jus).

## Controles académicos y documentales

- El servidor verifica contexto y titularidad. Un estudiante solo lee y modifica sus metas. Un docente solo obtiene padrones de secciones asignadas y biblioteca de los currículos de sus asignaciones activas.
- El código se genera con aleatoriedad criptográfica. Las operaciones de alta y restablecimiento reciben la contraseña por el mismo origen. Las respuestas devuelven código, rol, estado e identificador. Los cambios de rol, desactivación y restablecimiento revocan las sesiones existentes.
- Los PDF y DOCX se reciben con límites de tamaño. Se comprueban firma, MIME, integridad y huella. Se rechazan archivos cifrados, macros y contenido activo detectado. Los PDF escaneados sin texto quedan con estado de OCR requerido.
- Los archivos tienen nombres internos por UUID y se guardan fuera de la raíz pública. La descarga requiere sesión, alcance y aprobación cuando el lector es estudiante. El worker monta el volumen en modo lectura.
- El buscador incorpora solo vectores del perfil y verifica el registro PostgreSQL de cada fragmento devuelto. El texto del documento se trata como contenido y se representa escapado en la interfaz.
- La consulta se usa para el embedding local. El registro de métricas contiene tiempos, contexto, conteo y error. Los materiales de la demostración son sintéticos y carecen de datos del Anexo 7.

## Controles del Tutor Ausubel

- Los roles autorizan cada recurso. Las sesiones y conversaciones estudiantiles se limitan a su titular. El docente asignado ve progreso y asistencia preliminar en su curso. El laboratorio limita el historial al operador.
- Antes de invocar recuperación o generación, reglas locales detectan señales de riesgo, acoso, contenido explícito, actividades peligrosas, datos personales e intentos de solicitar instrucciones internas. Las consultas que activan estos controles guardan la categoría y una respuesta breve, con el texto de entrada omitido.
- El modelo recibe estrategia, una ventana acotada y fragmentos filtrados. Los campos de conversación, plan y fuente se marcan como datos. No hay herramientas o acceso a terminal, recursos privados, bases de datos ni acciones externas.
- El backend verifica el esquema, la pregunta, los límites educativos, números de fuente y permisos antes de publicar. Los registros técnicos conservan tiempos y códigos de error. Las trazas internas de razonamiento quedan fuera de la interfaz y la persistencia.
- Solo se registra interacción dentro de la pantalla de estudio. No se capturan pulsaciones, páginas externas, cámara, micrófono o capturas de pantalla. La ausencia detectable no se interpreta como desatención.
- La política local propone conservar texto durante 14 días. `docker compose exec -T backend python -m app.tutor.retention` muestra un recuento. La opción `--apply` requiere el procedimiento autorizado de conservación. Preserva tiempos, categorías e identificadores y redacta los textos y extractos vencidos. La fase actual usa solamente datos ficticios.

Los filtros son deterministas y los resultados curriculares del modelo se evaluarán con docentes antes de uso real. Un aviso de apoyo remite a docentes, familiares u otros adultos de confianza. El software no realiza vigilancia ni contacto automático.

## Alcance verificado de cifrado y restauración

- AES-256-GCM cifra respuestas de ficha, borradores, revisiones de observación, texto de incidencias y excepciones, y justificaciones de asistencia. Cada operación usa un nonce nuevo y autentica perfil, propósito e identificador. Un fallo de clave o integridad devuelve indisponibilidad sin exponer contenido. Hay claves independientes de demo e institucional en `~/.local/share/ausubel-edu/keys`. El directorio tiene modo `0700`. El backend solo lee la clave de campos de su perfil.
- La copia usa una segunda clave AES-256-GCM por perfil. Incluye PostgreSQL en formato de `pg_dump` y el almacén documental. La verificación restaura PostgreSQL y archivos en memoria temporal de un contenedor sin red. Compara las huellas registradas. El índice Qdrant es derivado y se recupera por reindexación. Coordina copias con periodos sin cargas documentales para una instantánea coherente.
- TLS de prueba protege el transporte HTTPS y la cookie segura. Argon2id protege las contraseñas mediante hashing. La protección en reposo por campo tiene cobertura parcial. Las tablas históricas de metas y conversaciones, archivos curriculares de los volúmenes y el índice vectorial todavía requieren una decisión de cifrado o clasificación antes de usar datos reales.
- El docente recibe datos de su oferta asignada y de matrículas vigentes. La ficha completa requiere que el estudiante la presente y marque la opción de compartir. Las solicitudes de apoyo funcionan con fichas privadas. Se auditan las lecturas de trayectoria y cambios sensibles. La conversación permanece fuera del panel.
- Conserva las claves aparte de las copias, con acceso restringido y respaldo local custodiado. Pendientes antes de una intervención real son la gestión y rotación institucional de claves, el alcance de retención de fichas, recuperación acreditada y control de exportaciones. El certificado local autofirmado se usa en pruebas. El tratamiento de datos personales se evalúa con la institución conforme a la normativa peruana. [Reglamento de la Ley N.º 29733](https://www.gob.pe/institucion/anpd/normas-legales/6554453-16-2024-jus)

## Controles científicos

- Los permisos globales de gestión, lectura y exportación solo se aplican junto con un permiso explícito de estudio. Se puede limitar la delegación a cohortes determinadas. El rol administrativo carece de acceso global a respuestas y exportaciones.
- Los registros de autorización guardan estado, actor y fecha. Referencias y textos sensibles nuevos usan AES-256-GCM con la clave por perfil de la fase 4 y propósito autenticado. Los documentos de autorización se conservan en custodia externa. El centro no acepta cargas del Anexo 7.
- El retiro cancela el acceso ordinario y aparta las respuestas de nuevas exportaciones y análisis del piloto. Se conserva la evidencia ya registrada y la decisión de retiro. Las copias previas requieren un procedimiento de custodia y disposición aprobado. Los plazos, responsables y borrado verificable siguen pendientes de aprobación institucional. El procedimiento vigente usa copias cifradas por perfil con restauración aislada.
- El tutor no recibe resultados, respuestas ni evaluaciones. Mientras O1 u O2 esté abierto y pendiente, el backend bloquea las solicitudes nuevas al tutor para ese estudiante.
- HTTPS de prueba, cifrado de los nuevos campos y permisos de exportación local están incorporados. La revisión previa a una intervención real todavía comprende cifrado histórico y de volúmenes, custodia y rotación de claves, retención de fichas y de datos científicos, permisos institucionales de exportación y soporte de Angular.

## Controles del laboratorio estadístico

- Cada consulta, ejecución, revisión o descarga exige alcance explícito al estudio y cohorte experimental de demostración. Los roles `student`, `teacher` y `admin` reciben `403` en los recursos de análisis; las cohortes piloto y reales quedan bloqueadas por el servidor. Las consultas desde el otro perfil o sin permiso de exportación devuelven `404`.
- Cada ejecución (`snapshot`, `result`, `engine_source`, `report`) y revisión (`evidence`) se cifra con AES-256-GCM autenticado por perfil, propósito e identificador. Las descargas (`pdf`, `zip`, `json`) se generan en memoria sin archivos temporales en disco, devuelven `Cache-Control: no-store`, registran auditoría con finalidad (`analysis_artifact_downloaded`), protegen celdas CSV frente a inyección de fórmulas y sustituyen códigos no autorizados por `RESERVADO-NNN`.
- Al consultar, revisar o descargar una ejecución previa, `verify_contributors` verifica que todos los participantes incluidos mantengan estado activo y autorizaciones vigentes; cualquier retiro o revocación posterior bloquea el acceso con `409` y obliga a congelar una ejecución nueva. La política de retención definitiva de instantáneas históricas y custodia de claves sigue pendiente antes de habilitar datos reales.
