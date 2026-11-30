# Informes científicos PDF y paquetes de exportación

El módulo de informes (`backend/app/research/analysis/report.py` y `artifacts.py`) genera documentos locales deterministas a partir de la instantánea y los resultados congelados de cada ejecución en PostgreSQL.

## Generación de informes PDF (`report.py`)

- **Biblioteca y formato**: `reportlab==5.1.2`, tamaño A4, `invariant=1` para estabilidad binaria, encabezados institucionales, numeración de páginas y gráfico vectorial del histograma de diferencias `PAAR`.
- **Marca obligatoria en demostraciones**: todas las páginas incluyen una banda inferior visible con el texto exacto:
  `DEMOSTRACIÓN — DATOS SINTÉTICOS — NO CONSTITUYE EVIDENCIA CIENTÍFICA`.
- **Plantillas deterministas**: el informe no utiliza LLM, no inventa citas bibliográficas y presenta como pendientes las conclusiones que exigen revisión del investigador.

### Estructura del documento

| Páginas | Secciones incluidas | Tablas y figuras |
|---|---|---|
| Portada | Título del informe, estudio, I.E.P. David Paul Ausubel, cohorte, perfil, diseño `G: O1 → X → O2`, ID de ejecución, fecha y versión del motor. | — |
| Estudio, instrumentos y depuración | Enfoque metodológico, versiones congeladas, flujo sin duplicación y comparación descriptiva del pretest en incluidos vs. excluidos. | Tablas 1–3 |
| Descriptivos y cambio observado | Resultados globales, dimensiones, indicadores exploratorios, matriz de transición $3 \times 3$ `PAAR` y distribución de diferencias. | Tablas 4–6 · Figura 1 |
| Supuestos, hipótesis y magnitud | Shapiro–Wilk sobre $D$, asimetría, atípicos retenidos, matriz de hipótesis (`HG`, `HE01`–`HE03`), corrección de Holm y tamaños del efecto ($d_z$ o $r$). | Tablas 7–9 |
| Evaluación tecnológica y limitaciones | TCRF local (identificando casos intermitentes `CP-08` y pendientes institucionales `CP-18`), latencia completa por condición térmica y carga, SUS (> 68) y limitaciones preexperimentales. | Tablas 10–11 |
| Reproducibilidad y anexos | Huellas SHA-256 del conjunto y del motor, versiones de Python y bibliotecas, opciones congeladas y anexos completos por variable y fase (`O1`, `O2`, `D`). | Tablas 12–14 |

## Paquete reproducible y exportaciones (`artifacts.py`)

El endpoint `POST /api/research/studies/{sid}/cohorts/{cid}/analysis/runs/{rid}/download` entrega formatos `pdf`, `zip` o `json` bajo autorización verificada (`responses` y `export`), cabecera `Cache-Control: no-store` y auditoría `analysis_artifact_downloaded` con finalidad obligatoria. Ningún archivo temporal se escribe en el disco del backend.

### Contenido del paquete ZIP

| Archivo | Contenido |
|---|---|
| `manifiesto.json` | Metadatos de ejecución, perfil, versiones de instrumentos, dependencias, opciones, $\alpha$, tolerancias y marca sintética. |
| `conjunto.json` | Instantánea canónica exacta cuya huella coincide con `dataset_sha256`. |
| `resultados.json` | Resultados numéricos congelados de la ejecución. |
| `informe.pdf` | Copia binaria idéntica del informe PDF congelado al crear la ejecución. |
| `motor.py` / `reproduce.py` / `requirements.txt` | Código fuente congelado del motor, dependencias fijadas y script de verificación autónoma. |
| `analisis.sps` | Sintaxis compatible con IBM SPSS (`GET DATA`, `SELECT IF`, `EXAMINE`, `T-TEST PAIRS`, `NPAR TESTS /WILCOXON`). |
| `pares.csv`, `inclusion.csv`, `descriptivos.csv`, `normalidad.csv`, `contrastes.csv`, `efectos.csv`, `transiciones.csv` | Matrices tabulares UTF-8 con protección contra inyección de fórmulas (`clean_csv`) y códigos `RESERVADO-NNN` en filas no autorizadas. |
| `sus.csv`, `casos_tecnicos.csv`, `latencias.csv`, `latencias_resumen.csv`, `diccionario.md` | Evidencia SUS, variable independiente del Tutor Virtual y diccionario de campos. |

### Declaración sobre IBM SPSS

`analisis.sps` se genera de forma automática con nombres de variables compatibles (`<= 64` caracteres, formatos `A24`, `A64`, `F1.0`, `F3.0`, `F8.0`). **IBM SPSS no se encuentra instalado ni ejecutado en el entorno local**, por lo que la generación de sintaxis no equivale a verificación ejecutada dentro de SPSS.

[Análisis estadístico](STATISTICAL_ANALYSIS.md) · [Reproducibilidad](REPRODUCIBILITY.md) · [Diccionario de datos](DATA_DICTIONARY.md)
