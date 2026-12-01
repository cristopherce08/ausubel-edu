#!/usr/bin/env python3
"""Genera los 6 manuales oficiales en Markdown y PDF con capturas reales verificadas."""
from pathlib import Path
import shutil
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ASSETS = DOCS / "assets/manuales"
SCREENS = ROOT / ".local/qa-phase7/screens"
SCREENS_STAT = ROOT / ".local/qa-phase7/screens-stat"

PRIMARY = colors.HexColor("#153d35")
MIST = colors.HexColor("#edf0e6")
LINE = colors.HexColor("#cdd6c8")
INK = colors.HexColor("#1d2e27")
MUTED = colors.HexColor("#50655a")
ACCENT = colors.HexColor("#e3ed9d")

IMAGE_SOURCES = {
    "ingreso.png": SCREENS / "00-ingreso-desktop.png",
    "est-inicio.png": SCREENS / "01-estudiante-inicio.png",
    "est-planificador.png": SCREENS_STAT / "planificador-semanal.png",
    "est-sesion.png": SCREENS / "03-estudiante-espacio.png",
    "est-trayectoria.png": SCREENS / "04-estudiante-trayectoria.png",
    "est-cuestionario.png": SCREENS_STAT / "05-cuestionario.png",
    "est-biblioteca.png": SCREENS / "06-estudiante-biblioteca.png",
    "est-movil.png": SCREENS / "mobile-student.png",
    "doc-inicio.png": SCREENS / "10-docente-inicio.png",
    "doc-grupos.png": SCREENS_STAT / "grupos-docente.png",
    "doc-biblioteca.png": SCREENS_STAT / "revision-documental.png",
    "doc-seguimiento.png": SCREENS / "12-docente-seguimiento.png",
    "doc-matriz.png": SCREENS_STAT / "05-matriz.png",
    "inv-centro.png": SCREENS / "21-investigador-centro.png",
    "inv-expertos.png": SCREENS_STAT / "05-juicio-expertos.png",
    "inv-piloto.png": SCREENS_STAT / "05-piloto.png",
    "inv-depuracion.png": SCREENS_STAT / "06-depuracion.png",
    "inv-supuestos.png": SCREENS_STAT / "06-supuestos.png",
    "inv-hipotesis.png": SCREENS_STAT / "06-hipotesis.png",
    "inv-informes.png": SCREENS_STAT / "06-informes.png",
    "inv-pedagogia.png": SCREENS_STAT / "laboratorio-pedagogico.png",
    "inv-rag.png": SCREENS_STAT / "laboratorio-rag.png",
    "adm-preheat.png": SCREENS / "07-admin-precalentamiento.png",
    "adm-cuentas.png": SCREENS / "31-admin-cuentas.png",
    "adm-academico.png": SCREENS / "32-admin-academico.png",
    "adm-grupos.png": SCREENS / "33-admin-grupos.png",
    "adm-movil.png": SCREENS / "mobile-admin.png",
}


def sync_assets() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    missing = [f"{k} <- {v}" for k, v in IMAGE_SOURCES.items() if not v.is_file()]
    if missing:
        raise SystemExit(f"Faltan capturas verificadas: {missing}")
    for dest_name, src in IMAGE_SOURCES.items():
        shutil.copy2(src, ASSETS / dest_name)


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ManualTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20,
            leading=24, textColor=PRIMARY, spaceAfter=6, alignment=0,
        ),
        "subtitle": ParagraphStyle(
            "ManualSubtitle", parent=base["Normal"], fontName="Helvetica", fontSize=10.5,
            leading=14, textColor=MUTED, spaceAfter=14,
        ),
        "h2": ParagraphStyle(
            "ManualH2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13,
            leading=17, textColor=PRIMARY, spaceBefore=12, spaceAfter=5,
        ),
        "body": ParagraphStyle(
            "ManualBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9.8,
            leading=13.5, textColor=INK, spaceAfter=5,
        ),
        "note": ParagraphStyle(
            "ManualNote", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=9.2,
            leading=12.5, textColor=PRIMARY,
        ),
        "caption": ParagraphStyle(
            "ManualCaption", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=8.5,
            leading=11, textColor=MUTED, spaceBefore=2, spaceAfter=8, alignment=1,
        ),
        "code": ParagraphStyle(
            "ManualCode", parent=base["Code"], fontName="Courier", fontSize=8.4,
            leading=11.5, textColor=INK, backColor=MIST, leftIndent=6, rightIndent=6,
            spaceBefore=4, spaceAfter=6,
        ),
    }


def _header_footer(title: str):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.6)
        canvas.line(doc.leftMargin, doc.pagesize[1] - 1.3 * cm, doc.pagesize[0] - doc.rightMargin, doc.pagesize[1] - 1.3 * cm)
        canvas.line(doc.leftMargin, 1.3 * cm, doc.pagesize[0] - doc.rightMargin, 1.3 * cm)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(PRIMARY)
        canvas.drawString(doc.leftMargin, doc.pagesize[1] - 1.05 * cm, f"Ausubel Edu 1.0.0-rc.1 · {title}")
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 0.9 * cm, f"Uso exclusivo en entorno local · Pág. {doc.page}")
        canvas.restoreState()
    return draw


def fit_image(path: Path, max_w: float, max_h: float) -> Image:
    with PILImage.open(path) as im:
        w, h = im.size
    ratio = min(max_w / w, max_h / h)
    return Image(str(path), width=w * ratio, height=h * ratio)


def manuals_spec() -> list[dict]:
    return [
        {
            "slug": "MANUAL_ESTUDIANTE",
            "title": "Manual del Estudiante",
            "subtitle": "Planificación de metas, sesiones cronometradas, tutor socrático y cuestionarios en Ausubel Edu",
            "intro": (
                "Ausubel Edu organiza tu estudio diario en torno a metas concretas y autorregulación del aprendizaje. "
                "Toda tu actividad permanece en el entorno local de la institución bajo códigos seudonimizados (por ejemplo `EST-...` o `DEMO-EST`)."
            ),
            "sections": [
                {
                    "heading": "1. Ingreso al espacio de estudio",
                    "body": [
                        "Abre la dirección local asignada en el navegador (`http://localhost:4280` en demostración o `https://localhost:4443` en entorno institucional).",
                        "Introduce el código de acceso entregado por el responsable y tu contraseña. Por seguridad, no compartas tu contraseña ni utilices datos personales dentro de las consultas.",
                    ],
                    "image": ("ingreso.png", "Pantalla de acceso seudonimizado de Ausubel Edu."),
                },
                {
                    "heading": "2. Planificador semanal de metas",
                    "body": [
                        "En el menú lateral selecciona **Planificador** para crear o revisar tus metas de estudio.",
                        "Cada meta define asignatura, unidad, tema, horario previsto, estrategia personal, recursos, criterio de logro y pasos concretos (submetas).",
                    ],
                    "bullets": [
                        "Solo puedes mantener una sesión activa en curso a la vez para evitar distracciones.",
                        "Puedes actualizar submetas o reprogramar metas pendientes mientras no estén cerradas.",
                    ],
                    "image": ("est-planificador.png", "Vista del Planificador semanal con metas y submetas."),
                },
                {
                    "heading": "3. Sesión cronometrada en tres fases y Tutor Ausubel",
                    "body": [
                        "En **Espacio de aprendizaje**, selecciona tu meta programada y presiona **Iniciar planificación** para confirmar tus pasos antes de pasar a **Ejecución y monitoreo**.",
                        "Durante la ejecución dispones del **Tutor Ausubel**, que responde paso a paso en cuatro niveles de pista sin resolver la tarea completa y citando únicamente material curricular autorizado.",
                    ],
                    "bullets": [
                        "Estados reales en pantalla: *Preparando orientación*, *Esperando disponibilidad* (si la cola local está ocupada), *Consultando material curricular*, *Generando orientación*, *Validando referencias* y *Respuesta disponible*.",
                        "Si necesitas ayuda docente directa, despliega **Quiero pedir ayuda a mi docente** para registrar una solicitud.",
                        "Al concluir la ejecución completa tu **Autorreflexión** privada para cerrar la sesión.",
                    ],
                    "image": ("est-sesion.png", "Espacio de aprendizaje activo con temporizador, alertas metacognitivas y Tutor Ausubel."),
                },
                {
                    "heading": "4. Mi trayectoria, Biblioteca y Cuestionarios",
                    "body": [
                        "En **Mi trayectoria** consultas tus sesiones completadas, tiempos activos y seguimiento docente. En **Biblioteca** lees o descargas únicamente los materiales aprobados para tus cursos.",
                        "Cuando el equipo investigador habilite un cuestionario (**PAAR** o **SUS**), ingresa a **Cuestionarios** para guardar borradores parciales y enviar cuando completes todos los reactivos.",
                    ],
                    "image": ("est-trayectoria.png", "Historial de sesiones completadas y continuidad de metas en Mi trayectoria."),
                },
                {
                    "heading": "5. Uso en dispositivo móvil y cuestionarios",
                    "body": [
                        "La plataforma adapta su menú, formularios y cuestionarios a pantallas móviles (`390 px`) sin desbordamiento horizontal.",
                    ],
                    "image": ("est-cuestionario.png", "Cuestionario seudonimizado PAAR con guardado parcial y envío explícito."),
                },
            ],
        },
        {
            "slug": "MANUAL_DOCENTE",
            "title": "Manual del Docente",
            "subtitle": "Gestión de grupos, biblioteca curricular verificada, seguimiento y registro de asistencia en Ausubel Edu",
            "intro": (
                "El portal docente permite administrar los materiales curriculares autorizados para tus asignaturas, revisar el avance de cada sección asignada y registrar asistencia en el programa de intervención."
            ),
            "sections": [
                {
                    "heading": "1. Inicio y consulta de grupos asignados",
                    "body": [
                        "Al ingresar con tu código docente (`DOC-...`), la vista **Inicio** y la sección **Mis grupos** muestran únicamente las secciones y asignaturas vinculadas a tu asignación académica.",
                        "No se muestran nombres reales sino códigos de participante para resguardar la confidencialidad.",
                    ],
                    "image": ("doc-inicio.png", "Panel inicial docente con cursos y grupos asignados."),
                },
                {
                    "heading": "2. Biblioteca curricular: carga, revisión, aprobación y vigencia",
                    "body": [
                        "En **Biblioteca** puedes subir documentos originales en formato `.pdf` (sin contenido activo) o `.docx`. El trabajador documental extrae los párrafos y los deja en espera de tu revisión.",
                        "Solo los documentos que tú apruebes pasan a indexarse en **Qdrant** y quedan visibles para estudiantes y citas del Tutor Ausubel. Si subes una nueva versión aprobada, la anterior se archiva automáticamente.",
                    ],
                    "image": ("doc-biblioteca.png", "Flujo docente de extracción, inspección de fragmentos y aprobación curricular."),
                },
                {
                    "heading": "3. Seguimiento académico sin invasión a chats privados",
                    "body": [
                        "En **Seguimiento** revisas tiempos activos, submetas completadas, avisos de monitoreo y solicitudes de acompañamiento de tus estudiantes, manteniendo cifradas y reservadas sus conversaciones privadas con el tutor.",
                        "Puedes registrar observaciones versionadas, recomendaciones de material aprobado o incidencias técnicas del protocolo.",
                    ],
                    "image": ("doc-seguimiento.png", "Seguimiento académico por sección y estudiante con observaciones docentes cifradas."),
                },
                {
                    "heading": "4. Programa de intervención y matriz de asistencia (12 bloques)",
                    "body": [
                        "En los bloques del programa vinculados a tus grupos, registra para cada sesión la asistencia (`presente`, `ausente` o `justificado`) y una nota verificable que luego alimenta el criterio de elegibilidad (`>= 10` de `12`).",
                    ],
                    "image": ("doc-matriz.png", "Matriz docente de asistencia por bloques semanales del programa de intervención."),
                },
            ],
        },
        {
            "slug": "MANUAL_INVESTIGADOR",
            "title": "Manual del Investigador",
            "subtitle": "Protocolo científico, validación psicométrica, laboratorio estadístico reproducible y evaluación del tutor",
            "intro": (
                "El portal investigador centraliza el protocolo preexperimental `G: O1 -> X -> O2`, la validación de instrumentos, las pruebas piloto y el Laboratorio Estadístico reproducible. En la versión actual `1.0.0-rc.1`, toda ejecución real permanece bloqueada en backend hasta completar la autorización institucional."
            ),
            "sections": [
                {
                    "heading": "1. Centro de Investigación y ciclo de estados del protocolo",
                    "body": [
                        "Desde **Centro de Investigación** gestionas estudios sintéticos de demostración (`Borrador` -> `Preparación` -> `Validación` -> `Piloto` -> `Preparado` -> `Pretest` -> `Intervención` -> `Postest` -> `Cerrado` -> `Archivado`).",
                        "La plataforma bloquea saltos fuera de secuencia, exige autorización institucional verificada + consentimiento de representante + asentimiento del participante, e impide exportaciones de estudios no sintéticos.",
                    ],
                    "image": ("inv-centro.png", "Vista principal del Centro de Investigación con secuencia protocolar y operacionalización."),
                },
                {
                    "heading": "2. Versiones de instrumentos, V de Aiken y Alfa de Cronbach",
                    "body": [
                        "Las versiones `PAAR` y `SUS` generan huella `SHA-256` al pasar a revisión e impiden modificaciones posteriores. En **Juicio de expertos** se calcula la **V de Aiken** por criterio y reactivo; en **Piloto**, el **Alfa de Cronbach** global y por dimensión antes de autorizar el pretest.",
                    ],
                    "image": ("inv-expertos.png", "Registro de jueces expertos y cálculo automático de V de Aiken."),
                },
                {
                    "heading": "3. Laboratorio estadístico y reproducibilidad",
                    "body": [
                        "Al cerrar un estudio, el **Laboratorio estadístico** depura pares completos con `>= 10/12` asistencias sin imputar faltantes y ejecuta normalidad de Shapiro–Wilk sobre diferencias $D$, prueba `t` pareada ($d_z$), prueba de Wilcoxon bilateral ($r$ de Rosenthal), ajuste de Holm como sensibilidad, gráficos SVG e indicadores técnicos (`TCRF`, latencias, `SUS`).",
                        "Cada corrida congela entrada, código del motor, resultados e informe PDF cifrados con AES-256-GCM y permite descargar el paquete `.zip` con `reproduce.py` y sintaxis SPSS (sin ejecución SPSS automática en local).",
                    ],
                    "table": [
                        ["Escenario demo verificado", "Propósito analítico", "Resultado observado"],
                        ["Semilla 20261130", "Flujo completo persistido (29 pares / 4 elegibles)", "Depuración sin duplicar pérdidas; SHA-256 reproducible"],
                        ["Escenario A", "Muestra completa elegible n = 30", "30/30 incluidos, paired_t, dz = 10.78, favorable"],
                        ["Escenario B", "Exclusión y trazabilidad (n = 12 -> 4 elegibles)", "8 excluidos detallados + bloqueo 409 versión postest"],
                        ["Escenario C", "Contrastes con positivos, negativos y empates (n = 14)", "8 positivos, 3 negativos, 3 ceros; exacto condicional Wilcoxon"],
                        ["Escenario D", "Caso límite: cambio cero y varianza nula (n = 3)", "Estado not_calculable con avisos small_sample y constant_differences"],
                    ],
                    "image": ("inv-depuracion.png", "Pestaña Preparación y depuración e inclusión del Laboratorio estadístico."),
                },
                {
                    "heading": "4. Supuestos, contrastes e informes congelados",
                    "body": [
                        "Las pestañas **Descriptivos**, **Supuestos**, **Hipótesis**, **Tamaños del efecto**, **Evaluación tecnológica** e **Informes e historial** permiten verificar diagnósticos visuales y registrar revisiones metodológicas firmadas.",
                    ],
                    "image": ("inv-supuestos.png", "Diagnóstico de normalidad, asimetría y gráficos SVG en Laboratorio estadístico."),
                },
                {
                    "heading": "5. Laboratorio RAG y Laboratorio Pedagógico",
                    "body": [
                        "En **Laboratorio RAG** y **Laboratorio pedagógico** evalúas consultas sintéticas por asignatura, tema, intención y nivel de pista, inspeccionando latencias desglosadas (cola, embedding, Qdrant, primer token y validación) y calificando con la rúbrica de 0 a 2 (ver también `docs/PEDAGOGICAL_VALIDATION.md` para la rúbrica docente de 11 criterios).",
                    ],
                    "image": ("inv-pedagogia.png", "Laboratorio pedagógico con telemetría desglosada y rúbrica evaluativa."),
                },
            ],
        },
        {
            "slug": "MANUAL_ADMINISTRADOR",
            "title": "Manual del Administrador",
            "subtitle": "Supervisión de servicios, precalentamiento de modelos, cuentas, claves cifradas, retención y respaldos",
            "intro": (
                "El rol administrador opera la infraestructura local en HTTP (`demo`) o HTTPS (`institutional`), supervisa Ollama y gestiona catálogos académicos, cuentas ficticias, claves AES-256-GCM, retención y copias de seguridad."
            ),
            "sections": [
                {
                    "heading": "1. Servicios locales, cola del tutor y precalentamiento de modelos",
                    "body": [
                        "En la vista **Inicio** (`#servicios`) verificas en tiempo real el estado de **PostgreSQL**, **Qdrant**, **Ollama** y **Modelos configurados** (`qwen3:4b` y `bge-m3:latest`).",
                        "Pulsa **Precalentar modelos** antes de iniciar una sesión o presentación para cargar ambos modelos en memoria GPU/RAM mediante solicitudes sintéticas mínimas (sin datos reales) y reducir la latencia fría.",
                    ],
                    "image": ("adm-preheat.png", "Panel de servicios locales y estado de precalentamiento en Administración local."),
                },
                {
                    "heading": "2. Gestión de cuentas ficticias y catálogos académicos",
                    "body": [
                        "En **Cuentas**, **Gestión académica** y **Grupos** administras periodos, niveles, grados, secciones, asignaturas, unidades, temas, matrículas y asignaciones docentes.",
                        "Al crear o restablecer contraseñas se exige un mínimo de **16 caracteres**, cifrado Argon2id y revocación inmediata de sesiones activas al cambiar rol, estado o contraseña.",
                    ],
                    "image": ("adm-cuentas.png", "Administración de cuentas seudonimizadas con acciones accesibles y diseño responsivo."),
                },
                {
                    "heading": "3. Gestión versionada de claves AES-256-GCM y cifrado histórico",
                    "body": [
                        "Las claves locales residen fuera del repositorio en `~/.local/share/ausubel-edu/keys/` con permisos `0o700` en directorio, `0o444` en `*-fields.key` y `0o400` en `*-backup.key`.",
                        "El sistema admite anillos versionados (`v2`, claves `k1`, `k2`, `k3`...) para rotar claves sin perder acceso a registros históricos, custodiando copias cifradas de llaves previas.",
                    ],
                    "code": (
                        "python3 scripts/phase4-keys.py status\n"
                        "uv run --no-project --python 3.12 --with cryptography python scripts/phase4-keys.py verify --profile demo\n"
                        "python3 scripts/phase4-keys.py rotate --profile demo --apply   # vista previa sin --apply\n"
                        "python3 scripts/phase4-keys.py rewrap --profile demo --apply\n"
                        "python3 scripts/protect-historical.py --profile institutional"
                    ),
                },
                {
                    "heading": "4. Políticas técnicas de retención (vista previa obligatoria)",
                    "body": [
                        "`scripts/retention.py` opera siempre en modo vista previa y requiere confirmación explícita (`--apply --confirm CONFIRMAR-RETENCION-<PERFIL>`) además de validar sesiones activas y revisiones estadísticas.",
                    ],
                    "code": (
                        "make retention-preview-demo\n"
                        "make retention-preview-institutional"
                    ),
                },
                {
                    "heading": "5. Copias de seguridad consolidadas y prueba de restauración aislada",
                    "body": [
                        "`scripts/protected-backup.py` empaqueta PostgreSQL (`pg_dump`), colecciones Qdrant (`.snapshot`), archivos en `/app/storage` y configuración saneada con manifiesto SHA-256 bajo cifrado AES-256-GCM, y valida restauración completa en contenedores aislados.",
                    ],
                    "code": (
                        "make backup-demo && make verify-demo\n"
                        "make backup-institutional && make verify-institutional"
                    ),
                },
            ],
        },
        {
            "slug": "MANUAL_INSTALACION",
            "title": "Manual de Instalación, Operación y Mantenimiento Local",
            "subtitle": "Despliegue reproducible, perfiles HTTP/HTTPS, Ollama nativo en Apple Silicon y solución de fallos",
            "intro": (
                "Ausubel Edu opera 100 % en local sin depender de nube ni APIs externas. Este manual detalla los requisitos verificados en macOS Apple Silicon (Apple M4 Pro) y el flujo estándar de operación."
            ),
            "sections": [
                {
                    "heading": "1. Prerrequisitos y arquitectura local",
                    "body": [
                        "Asegúrate de contar con Docker Desktop (con Compose v2+), Ollama nativo ejecutándose en `127.0.0.1:11434` con `qwen3:4b` y `bge-m3:latest` descargados, Python `3.12+` con `uv`, y Node.js `v24+` (para compilación local o auditorías npm).",
                    ],
                    "table": [
                        ["Componente", "Función local", "Puerto / Exposición"],
                        ["Frontend Nginx HTTP", "Perfil demo y SPA Angular 21 LTS", "127.0.0.1:4280 (solo loopback)"],
                        ["Frontend Nginx HTTPS", "Perfil institucional TLS local (RSA 3072)", "127.0.0.1:4443 (solo loopback)"],
                        ["Backend FastAPI + Worker", "API síncrona/SSE y cola documental", "Solo red interna Docker (8000)"],
                        ["PostgreSQL 17 Alpine", "Persistencia relacional y cargas AES-256-GCM", "Solo red interna Docker (5432)"],
                        ["Qdrant v1.15.5", "Colecciones vectoriales aisladas por perfil", "Solo red interna Docker (6333)"],
                        ["Ollama nativo", "Inferencia `qwen3:4b` y embeddings `bge-m3`", "127.0.0.1:11434 (host.docker.internal)"],
                    ],
                },
                {
                    "heading": "2. Verificación previa e instalación reproducible con Makefile",
                    "body": [
                        "Ejecuta las comprobaciones iniciales antes de levantar contenedores. Si Ollama no responde en tu terminal, exporta `OLLAMA_HOST=127.0.0.1:11434`.",
                    ],
                    "code": (
                        "make check                 # Verifica Docker, Ollama, modelos, espacio, claves y puertos\n"
                        "make start-demo            # Configura .env, credenciales ficticias, claves e inicia perfil demo\n"
                        "make start-institutional   # Genera TLS localhost, claves institucionales e inicia perfil HTTPS"
                    ),
                },
                {
                    "heading": "3. Operación cotidiana y verificación de estado",
                    "body": [
                        "Usa los comandos estándar para precalentar modelos, revisar salud y ejecutar baterías de prueba:",
                    ],
                    "code": (
                        "make status                # Estado de contenedores de ambos perfiles y resumen de claves\n"
                        "make preheat-demo          # Carga sintética controlada de qwen3:4b y bge-m3\n"
                        "make test-smoke            # Comprobación rápida de plataforma y cola FIFO\n"
                        "make test-security         # Pruebas unitarias de claves/retención y auditoría HTTP/HTTPS\n"
                        "make stop-demo             # Detiene contenedores demo conservando volúmenes"
                    ),
                    "image": ("adm-preheat.png", "Verificación visual del estado en línea y cola acotada del tutor."),
                },
                {
                    "heading": "4. Respaldo periódico, migración y solución de incidencias",
                    "body": [
                        "Si tras reiniciar Docker un contenedor `worker` arranca milisegundos antes de PostgreSQL, vuelve a ejecutar `docker compose up -d --wait` (o `make start-demo`). Antes de actualizar imágenes o claves, genera y verifica un respaldo consolidado.",
                    ],
                    "code": (
                        "make backup-demo && make verify-demo\n"
                        "docker compose --profile demo exec -T backend alembic check"
                    ),
                },
            ],
        },
        {
            "slug": "MANUAL_SUSTENTACION",
            "title": "Manual de Preparación y Conducción de Sustentación Académica",
            "subtitle": "Guía paso a paso para demostración segura en perfil demo preservando intacto el entorno institucional",
            "intro": (
                "Este documento guía al expositor durante la demostración en vivo de Ausubel Edu. El modo sustentación opera estrictamente sobre el perfil `demo` (`http://localhost:4280`) y bloquea de raíz cualquier acceso al perfil `institutional`."
            ),
            "sections": [
                {
                    "heading": "1. Regla de oro antes de exponer",
                    "body": [
                        "**Nunca ejecutes pruebas en vivo sobre el perfil institucional (`4443`) ni muestres contraseñas o archivos en `.local/` fuera de la consola del expositor.**",
                        "La preparación automática verifica la disponibilidad de Ollama, sube o valida el corpus multiáreas (Ciencia y Tecnología, Matemática, Comunicación), deja lista una meta/sesión de ejemplo y precalienta `qwen3:4b` + `bge-m3:latest`.",
                    ],
                },
                {
                    "heading": "2. Preparación reproducible previo a la defensa",
                    "body": [
                        "Ejecuta los siguientes comandos 10 minutos antes de iniciar la exposición:",
                    ],
                    "code": (
                        "make check\n"
                        "make scenarios-demo   # Opcional si deseas mostrar Escenarios A, B, C y D frescos\n"
                        "make sustentacion     # Precalienta modelos, verifica 6 materiales, meta y muestra claves demo"
                    ),
                    "note": (
                        "Nota de seguridad: el comando `make sustentacion` imprime las credenciales de demostración únicamente en la terminal local interactiva "
                        "para el expositor y jamás las escribe en reportes, capturas ni archivos del repositorio."
                    ),
                },
                {
                    "heading": "3. Guion sugerido de demostración (10 minutos)",
                    "table": [
                        ["Minuto", "Portal / Vista", "Qué mostrar y mensaje clave"],
                        ["0:00–1:30", "Acceso + Admin (`DEMO-ADM`)", "Separación de perfiles, 4 servicios saludables y panel de precalentamiento + cola 2 activas / 6 en espera."],
                        ["1:30–4:00", "Docente (`DEMO-DOC`)", "Biblioteca curricular (extracción/aprobación PDF-DOCX), seguimiento sin espiar chats y matriz 10/12 de asistencia."],
                        ["4:00–6:30", "Estudiante (`DEMO-EST`)", "Planificador, inicio de sesión en 3 fases, pregunta en Tutor Ausubel con etapas SSE reales, cita `[1]` verificada y pistas socráticas 1–4."],
                        ["6:30–9:00", "Investigador (`DEMO-INV`)", "Centro de Investigación (bloqueo real activo), Laboratorio estadístico con Escenario A (`n=30`) o B (`exclusión`) + descarga de ZIP reproducible."],
                        ["9:00–10:00", "Terminal / Seguridad", "Mostrar estado de claves versionadas AES-256-GCM y resultado de verificación aislada de respaldo (`manifest_verified: true`)."],
                    ],
                    "image": ("est-sesion.png", "Demostración recomendada del flujo estudiante: temporizador, meta y tutor con cita verificable."),
                },
                {
                    "heading": "4. Plan de contingencia durante la presentación",
                    "bullets": [
                        "**Si el primer turno tarda ~3 s:** explica que corresponde a carga inicial si expiraron los 10 minutos de `keep_alive`; tras precalentar vuelve a ~0,9 s.",
                        "**Si se consulta fuera del temario:** aprovecha para mostrar cómo el tutor rechaza alucinar y responde limitación curricular honesta (`insufficient_knowledge`).",
                        "**Si alguien pregunta por investigación real:** aclara que el estudio con participantes reales sigue bloqueado en código hasta contar con aprobación ética, validación pedagógica y autorización institucional.",
                    ],
                    "image": ("inv-informes.png", "Pestaña de Informes PDF y paquete ZIP reproducible listos para mostrar al jurado."),
                },
            ],
        },
    ]


def write_markdown(spec: dict) -> Path:
    lines = [
        f"# {spec['title']}",
        "",
        f"*{spec['subtitle']}*",
        "",
        spec["intro"],
        "",
    ]
    for sec in spec["sections"]:
        lines.append(f"## {sec['heading']}")
        lines.append("")
        for p in sec.get("body", []):
            lines.append(p)
            lines.append("")
        for b in sec.get("bullets", []):
            lines.append(f"- {b}")
        if sec.get("bullets"):
            lines.append("")
        if "table" in sec:
            rows = sec["table"]
            lines.append("| " + " | ".join(rows[0]) + " |")
            lines.append("| " + " | ".join("---" for _ in rows[0]) + " |")
            for row in rows[1:]:
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")
        if "code" in sec:
            lines.append("```sh")
            lines.append(sec["code"])
            lines.append("```")
            lines.append("")
        if "note" in sec:
            lines.append(f"> [!IMPORTANT]")
            lines.append(f"> {sec['note']}")
            lines.append("")
        if "image" in sec:
            img_name, caption = sec["image"]
            lines.append(f"![{caption}](assets/manuales/{img_name})")
            lines.append(f"*{caption}*")
            lines.append("")
    md_path = DOCS / f"{spec['slug']}.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path


def write_pdf(spec: dict, styles: dict) -> Path:
    pdf_path = DOCS / f"{spec['slug']}.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path), pagesize=letter,
        leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.9 * cm, bottomMargin=1.8 * cm,
        title=spec["title"], author="Ausubel Edu 1.0.0-rc.1",
    )
    avail_w = letter[0] - 3.6 * cm
    story = [
        Paragraph(esc(spec["title"]), styles["title"]),
        Paragraph(esc(spec["subtitle"]), styles["subtitle"]),
        Paragraph(esc(spec["intro"]), styles["body"]),
        Spacer(1, 6),
    ]
    for sec in spec["sections"]:
        story.append(Paragraph(esc(sec["heading"]), styles["h2"]))
        for p in sec.get("body", []):
            story.append(Paragraph(esc(p).replace("**", ""), styles["body"]))
        if sec.get("bullets"):
            items = [
                ListItem(Paragraph(esc(b).replace("**", ""), styles["body"]), leftIndent=14)
                for b in sec["bullets"]
            ]
            story.append(ListFlowable(items, bulletType="bullet", start="•"))
            story.append(Spacer(1, 4))
        if "table" in sec:
            data = [[Paragraph(esc(cell), styles["body"]) for cell in row] for row in sec["table"]]
            col_w = avail_w / len(data[0])
            tbl = Table(data, colWidths=[col_w] * len(data[0]), repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), MIST),
                ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(Spacer(1, 4))
            story.append(tbl)
            story.append(Spacer(1, 6))
        if "code" in sec:
            code_html = "<br/>".join(esc(line) for line in sec["code"].splitlines())
            story.append(Paragraph(code_html, styles["code"]))
        if "note" in sec:
            box = Table([[Paragraph(esc(sec["note"]), styles["note"])]], colWidths=[avail_w])
            box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), MIST),
                ("LINEBEFORE", (0, 0), (0, -1), 3, PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(Spacer(1, 4))
            story.append(box)
            story.append(Spacer(1, 6))
        if "image" in sec:
            img_name, caption = sec["image"]
            story.append(Spacer(1, 4))
            story.append(fit_image(ASSETS / img_name, avail_w * 0.94, 10.5 * cm))
            story.append(Paragraph(esc(caption), styles["caption"]))

    cb = _header_footer(spec["title"])
    doc.build(story, onFirstPage=cb, onLaterPages=cb)
    return pdf_path


def main() -> None:
    sync_assets()
    styles = build_styles()
    generated = []
    for spec in manuals_spec():
        md = write_markdown(spec)
        pdf = write_pdf(spec, styles)
        generated.append({"md": str(md.relative_to(ROOT)), "pdf": str(pdf.relative_to(ROOT)), "pdf_bytes": pdf.stat().st_size})
    for row in generated:
        print(row)


if __name__ == "__main__":
    main()
