# Sistema de diseño

El acceso combina un panel editorial verde con el ciclo de estudio ilustrado y un formulario sobre papel claro. Los espacios de rol comparten una navegación estable y una página inicial con contenido específico. El símbolo geométrico y la ilustración SVG son provisionales.

## Identidad

Edita `frontend/public/brand/identity.json` para cambiar nombre, institución, localidad, logo, recurso gráfico, colores y tipografías. Los SVG están en `frontend/public/brand/`. Usa rutas de ese directorio. Las familias Figtree y Newsreader se distribuyen localmente. Las nuevas familias deben incluir sus archivos, licencias y declaración CSS local. Revisa contraste y la paleta de los SVG al cambiar la identidad.

## Tokens

| Capa | Ejemplos | Uso |
|---|---|---|
| Primitivos | `--paper`, `--ink`, `--fern`, `--space-4` | Valores cromáticos y escala de espacio. |
| Semánticos | `--surface`, `--primary`, `--accent`, `--muted`, `--font-display` | Superficie, contraste, identidad y jerarquía. |
| Componentes | `--control-height`, `--control-radius`, `--control-outline` | Controles y foco visibles. |

| Componente | Estados y comportamiento |
|---|---|
| Botón primario | Acción única del formulario. Foco visible, procesamiento con texto y estado deshabilitado. |
| Botón secundario | Acciones de lectura o actualización con borde y fondo claro. |
| Campo | Etiqueta persistente, contraste en el borde y tratamiento de error. Contraseña visible bajo control del usuario. |
| Estado de carga | Barras sin información simulada. Indicación accesible al consultar los servicios. |
| Estado vacío | Describe el estado actual y el propósito del espacio. |
| Estado de servicio | Texto e icono con estado y duración de la comprobación. |

La navegación secundaria pasa a disposición superior en pantallas estrechas. Se respeta `prefers-reduced-motion`. Los iconos informativos tienen texto o nombre accesible. La interfaz de usuario se verifica por teclado y a distintos anchos. La base global está en `frontend/src/styles.scss`.

## Pantallas de la fase 2

- Gestión académica y grupos usan tablas y un panel lateral de edición. Los controles de catálogo mantienen el significado de activo e inactivo explícito.
- El planificador muestra siete días, horario de Perú, objetivos y progreso mediante un elemento `progress`. En pantallas pequeñas los días se presentan en orden vertical.
- La biblioteca usa una lista editorial de versiones y un detalle con procedencia, aprobación, procesamiento, texto y descarga autorizada.
- El laboratorio usa un formulario de alcance, un panel de índice y resultados con datos de latencia y similitud. Los fragmentos se representan como citas de texto.
- El menú identifica la ruta activa y mantiene el acceso por teclado y los estados de carga, error y vacío.

## Espacio de aprendizaje

El encabezado reúne la fase y el reloj. En escritorio el cuaderno de metas y materiales ocupa el área principal y el Tutor Ausubel tiene una columna propia. A ancho reducido, Estudio y Tutor Ausubel alternan mediante botones con estado anunciado. Las orientaciones se leen como anotaciones editoriales con pregunta destacada y fuentes al pie. Los avisos tienen una sola superficie de énfasis y se pueden descartar. El reloj deriva de una muestra del servidor y evita anunciar cada segundo al lector de pantalla.

La tabla docente muestra códigos, tiempos y estado de los pasos. El laboratorio separa consulta, historial, citas y pauta de evaluación. Los enlaces, botones y controles conservan los tokens, el foco visible y la identidad de las fases anteriores.

## Cierre y seguimiento

- La ficha usa una línea de fases, el registro factual en una columna y la autoevaluación en el área principal. En móvil el registro precede al formulario. El tutor ofrece una pregunta a petición y mantiene las consultas curriculares en una sección desplegable.
- Mi trayectoria sitúa la última reflexión antes del historial. Los filtros conservan títulos y etiquetas visibles. La meta nueva se prepara en un formulario editable y requiere confirmación.
- Seguimiento docente ofrece recuentos de estados y una tabla desplazable por teclado. El detalle individual usa una línea temporal. El calendario y la asistencia usan fechas, etiquetas textuales y recuentos semanales con procedencia.
- El diseño conserva tipografías, color y tokens institucionales. Los controles interactivos exponen nombres accesibles y estados. Los mensajes de guardado usan avisos en vivo.

## Centro de Investigación

La página de protocolo usa una línea de etapas y la secuencia O1, X y O2 junto con las cifras previstas. Las matrices y juicios usan tablas con encabezados semánticos. Los formularios usan los tokens institucionales y un estado textual para permisos, validación y cierres. El cuestionario usa grupos de opciones de radio con leyendas por reactivo, seis preguntas por página, revisión de faltantes y confirmación de envío. El navegador carece de resultados de puntuación del estudiante.
