# Reproducibilidad, trazabilidad y separación funcional

Cada ejecución en el Laboratorio Estadístico congela su entrada analítica, su código fuente de cálculo, su configuración y sus salidas en PostgreSQL sin sobrescribir ejecuciones previas. Si cambian los datos o las opciones, se registra una nueva fila en `research_statistical_runs`.

## Registro de ejecución y huellas criptográficas

Cada registro almacena:

- **Identificación**: `id` (UUID), `study_id`, `cohort_id`, `actor_id`, `profile` (`demo` o `institutional`) y `created_at`.
- **Configuración congelada (`options`)**: `method`, `wilcoxon`, `continuity`, `holm`, `inclusion`, `sensitivity` y `release`.
- **Entorno (`libraries` y `engine_version`)**: versión del motor (`1.0.0`) y versiones fijadas de Python (`3.12.16`), NumPy (`2.3.5`), SciPy (`1.16.3`) y ReportLab (`5.1.2`).
- **Integridad**: `dataset_sha256` (SHA-256 de la serialización JSON canónica ordenada sin `NaN` de `snapshot`) y `engine_sha256` (SHA-256 de `backend/app/research/analysis/engine.py`).
- **Cargas cifradas con AES-256-GCM**: `snapshot` (datos capturados e IDs de participantes contribuyentes), `result`, `engine_source` y `report` (PDF y diccionario congelados).
- **Revisiones metodológicas**: la tabla `research_statistical_reviews` guarda un historial inmutable de revisiones (`reviewed` o `changes_requested`) con referencia cifrada, actor y fecha.

## Procedimiento de reproducción independiente

Tras descargar el paquete ZIP desde la API o la interfaz (`/espacio/researcher/estadistica`):

```sh
unzip ausubel-demo-<id>.zip -d verificacion-local
cd verificacion-local
uv run --no-project --python 3.12 --with-requirements requirements.txt python reproduce.py
```

El script `reproduce.py`:

1. Verifica que las versiones instaladas de `numpy` y `scipy` coincidan exactamente con `manifiesto.json`.
2. Comprueba los SHA-256 locales de `conjunto.json` y `motor.py`.
3. Ejecuta `motor.run(conjunto, opciones)` y compara recursivamente el diccionario resultante contra `resultados.json` bajo tolerancias `rel_tol = 1e-9` y `abs_tol = 1e-10`.

## Protección de datos, retiros y retención

- Al leer, revisar o descargar una ejecución previa, `verify_contributors` comprueba contra PostgreSQL que ninguno de los participantes incluidos haya pasado a estado `withdrawn` ni perdido sus autorizaciones vigentes. Si ocurrió un retiro o revocación posterior, el acceso a esa instantánea devuelve `409 Conflict` y exige generar una nueva ejecución sobre el conjunto vigente.
- Los códigos de participantes no autorizados aparecen seudonimizados como `RESERVADO-NNN` en `inclusion.csv` y excluidos de `pares.csv`.
- **Pendientes antes de uso real**: definición institucional de plazos de retención de conjuntos congelados tras retiro, rotación/custodia de claves AES-256-GCM y política de disposición de respaldos históricos.

## Requisitos del protocolo vs. funcionalidades técnicas complementarias

| Categoría | Elementos incluidos |
|---|---|
| **Requisitos nucleares del documento de investigación** | Diseño `G: O1 → X → O2`, depuración por pares completos sin imputación, asistencia mínima `10/12`, descriptivos (`Pre`, `Post`, `D`), baremos `PAAR` e indicadores, $\Delta\%$, Shapiro–Wilk sobre $D$, `t` pareada, $d_z$, Wilcoxon bilateral, $r$ de Rosenthal, matriz `HG` + `HE01`–`HE03`, TCRF, latencia, SUS (`> 68`) y limitaciones preexperimentales. |
| **Funcionalidades técnicas complementarias** | Interfaz interactiva de siete áreas con gráficos SVG, corrección de Holm como sensibilidad, análisis suplementario por excepción de calendario, paquete ZIP con `reproduce.py`, sintaxis SPSS sin ejecución local, flujo de revisiones metodológicas y cifrado autenticado por ejecución. |

[Análisis estadístico](STATISTICAL_ANALYSIS.md) · [Validación estadística](STATISTICAL_VALIDATION.md) · [Seguridad](SECURITY.md)
