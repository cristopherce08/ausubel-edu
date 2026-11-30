# Diccionario de exportaciones científicas

Las descargas CSV son UTF-8, con coma, encabezados estables y fecha ISO 8601. Valores faltantes quedan vacíos. Conjuntos de prueba llevan la marca `DEMOSTRACIÓN`. Un booleano se escribe como 1 o 0. En Python funcionan con `csv.DictReader`. En SPSS usa importación delimitada por comas y conserva los códigos como texto.

## Campos comunes

| Campo | Tipo | Significado |
|---|---|---|
| estudio_id, cohorte_id | UUID textual | Claves técnicas de estudio y cohorte consultada |
| cohorte_tipo, cohorte_recorrido | Texto | Marca demo y recorrido piloto o experimental |
| perfil, marca | Texto | Perfil local y denominación de demostración |
| exportado_en | Fecha UTC ISO | Inicio de generación del archivo |
| esquema_version, reglas_version | Texto | Versión del CSV y de las fórmulas |
| participante_codigo | Texto | Código de investigación seudonimizado |
| instrumento_version, version_huella | Entero y cadena hexadecimal | Número local del instrumento y huella de definición |

## Conjuntos

| Conjunto | Grano | Campos específicos |
|---|---|---|
| participants | Una persona autorizada | Código y estado |
| experts | Un reactivo y criterio | Versión, reactivo, criterio, n, v y p vacío mientras la significación esté pendiente |
| pilot, pretest, posttest | Una persona asignada y un reactivo | Estado de respuesta, reactivo y valor observado |
| sus | Una persona asignada y un reactivo | Estado, valor y puntaje SUS de la respuesta completa, repetido en sus diez filas |
| indicators | Una persona, aplicación e indicador | Código, directo, porcentaje, baremo |
| dimensions | Una persona, aplicación y dimensión | Código, directo, porcentaje, baremo cuando existe |
| global | Una persona y aplicación PAAR | Puntaje global, porcentaje y baremo |
| attendance | Una persona y fecha programada | Número de sesión, estado y revisión docente vigente |
| technical | Un registro auditado de un caso | Código CP, historia, estado, referencia de evidencia, versión y fecha |
| latencies | Un intento | Estado, latencia completa en ms cuando se registró, modelo frío o caliente, carga y versión |
| pairs | Una persona con O1 y O2 completos y misma versión | Diez constructos con sufijos pre, post y dif. Asistencias, elegibilidad, decisión y motivo. |

En `pairs`, los constructos son `nfme`, `egot`, `famm`, `cvap`, `naac`, `reaf`, `planificacion`, `ejecucion`, `autorreflexion` y `paar`. `inclusion_decidida` queda vacía hasta una decisión explícita. `motivo_exclusion` procede del criterio calculado o la decisión registrada. Las filas sin par completo aparecen en la matriz de la aplicación. Para alfa usa `pilot.csv` y deriva una matriz de participante por reactivo sin imputar.

Los estados de respuesta son `pending`, `partial` y `submitted`. Los valores de reactivo son enteros. Una celda vacía significa falta de registro. El servidor protege texto susceptible de interpretarse como fórmula y audita finalidad y cantidad de filas. La aplicación evita exportar credenciales, conversaciones, referencias a autorizaciones y datos directamente identificables. Custodia los archivos como datos protegidos.

## Paquete reproducible del laboratorio estadístico (Fase 6)

Las descargas ZIP desde `/api/research/studies/{sid}/cohorts/{cid}/analysis/runs/{rid}/download` añaden al conjunto anterior las tablas congeladas de análisis (`pares.csv`, `inclusion.csv`, `descriptivos.csv`, `normalidad.csv`, `contrastes.csv`, `efectos.csv`, `transiciones.csv`, `sus.csv`, `casos_tecnicos.csv`, `latencias.csv`, `latencias_resumen.csv`), `manifiesto.json`, `conjunto.json`, `resultados.json`, `informe.pdf`, `motor.py`, `reproduce.py`, `requirements.txt`, `analisis.sps` y `diccionario.md` (contenido en `backend/app/research/analysis/dictionary.md`). Las filas sin autorización vigente en `inclusion.csv` se seudonimizan como `RESERVADO-NNN`. Véase [Informes y exportaciones](REPORTS.md). 
