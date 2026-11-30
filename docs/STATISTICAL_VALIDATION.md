# Validación estadística independiente (AE)

La verificación del laboratorio estadístico utiliza la nomenclatura independiente **`AE-01` a `AE-16`** en `tests/test_statistical_engine.py`, `tests/test_statistical_lab.py` y `tests/test_statistical_browser.py`. Esta serie no modifica ni altera el denominador oficial de los 18 casos funcionales `CP-01` a `CP-18` (TCRF).

## Cobertura de pruebas unitarias (`tests/test_statistical_engine.py`)

| Caso | Escenario cubierto | Referencia matemática y comprobaciones |
|---|---|---|
| `AE-01` | Descriptivos, cuartiles lineales, $n = 0$ y $n = 1$ | Varianza muestral (`ddof=1`), $Q_1, Q_3$, RIC y manejo de indefinidos en muestras vacías o unitarias. |
| `AE-02` | Baremos, bordes exactos y matriz de transición | Cortes `<= 55`, `56..88`, `>= 89`, conteos emparejados y retorno `None` en dimensiones sin baremo aprobado. |
| `AE-03` | Shapiro–Wilk sobre diferencias $D$, Q–Q, caja, asimetría y casos degenerados | Comparación numérica directa de $W$ en distribución normal, rechazo con asimetría/atípicos retenidos, diferencias constantes (`constant`) y $n < 3$ (`insufficient`). |
| `AE-04` | `t` pareada bilateral, IC 95 % y $d_z$ de Cohen | Verificación contra cálculo manual exacto en `[1,2,3,4,5]` (positivo), signo negativo en `[-1..-5]` y rechazo de cálculo con varianza nula (`p=None`). |
| `AE-05` | Sentido del contraste en motor de decisión | Distingue cambio significativo favorable (`favorable`), significativo desfavorable (`unfavorable`) y varianza nula (`not_calculable`). |
| `AE-06` | Wilcoxon exacto condicional, empates, ceros y no calculable | Muestra `[1,1,1,0]` ($W=0$, $T^+=6$, 3 empates, 1 cero, $p = 0,25$ exacto condicional, $Z$ y $r$ ausentes), `[1,1,-1,0]` ($p=1$), `[0]*8` ($p=\text{None}$) y $n_{\neq 0} < 3$. |
| `AE-07` | Wilcoxon asintótico con corrección por continuidad y $r$ de Rosenthal | Verificación algebraica de $Z = -(10,5 - 0,5)/\sqrt{22,75}$ y denominador $n_{\neq 0} = 6$ en $r = |Z|/\sqrt{6}$. |
| `AE-08` | Variación porcentual, corrección de Holm y frontera $p = 0,05$ | Verifica $\Delta\%$ con media base nula (`None`), Holm escalonado (`family_size=4`) con un valor ausente, $p = 0,05 \Rightarrow \text{not\_rejected}$ y $n = 2 \Rightarrow \text{insufficient}$. |
| `AE-09` | SUS y denominadores de latencia | Verifica criterio estricto $\text{SUS} > 68$ (`68 => False`), conteo de incompletos y denominadores separados para disponibilidad vs. media/p95 válida. |
| `AE-10` | Asimetría y atípicos retenidos sin eliminación | Conserva $n = 8$ y atípico `+32`, activa `outliers_retained`, selecciona Wilcoxon y devuelve `not_calculable` con un único par distinto de cero. |
| `AE-15` | Wilcoxon asimétrico, bimodal simétrico, $t$ forzada y sensibilidad | Verifica revisión por asimetría bajo Wilcoxon, `favorable`/`unfavorable` en datos no normales simétricos, `assumptions_review` al forzar `t` y cálculo suplementario por excepción. |
| `AE-16` | Guardas de discrepancia $p$/$|Z|$ y muestra asintótica pequeña | Verifica `method_review` ante discrepancia entre $p < 0,05$ y $|Z| > 1,96$, y `assumptions_review` con `small_asymptotic_sample` cuando $n_{\neq 0} < 20$. |

## Cobertura de integración y navegador

| Caso | Archivo | Alcance verificado en HTTP y HTTPS |
|---|---|---|
| `AE-11` | `tests/test_statistical_lab.py` | Depuración sin duplicar pérdidas en el escenario persistido (`semilla 20261130`), reproducibilidad entre ejecuciones sucesivas (`dataset_sha256` idéntico), inclusión confirmada vs. elegibles y bloqueo 403 sobre cohorte piloto. |
| `AE-12` | `tests/test_statistical_lab.py` | Generación y descarga autenticada de `pdf`, `zip` y `json`; marca sintética en todas las páginas del PDF; coincidencia de huellas SHA-256 en el paquete; ejecución autónoma de `reproduce.py`; registro de revisión metodológica. |
| `AE-13` | `tests/test_statistical_lab.py` | Denegación 403 a roles sin acceso (`admin`, `teacher`, `student`), aislamiento 404 entre perfiles HTTP/HTTPS y entre investigadores sin permiso de exportación, y auditoría `analysis_run_read`. |
| `AE-14` | `tests/test_statistical_browser.py` | Recorrido completo en Chrome (escritorio y móvil 390×875): selección de estudio, ejecución persistida, interacción en gráficos SVG, ausencia de etiquetas `-0`, revisión de latencia SUS/frío, vista móvil sin desbordamiento y descarga real de PDF. |

## Escenario sintético verificado (semilla `20261130`)

Los resultados numéricos del escenario persistido de fase 5 en el perfil de demostración se verificaron directamente contra la base de datos:

- **Depuración real**: 30 participantes registrados, 29 autorizados, 30 pretest completos, 29 postest completos, 29 pares completos, 28 pares completos autorizados, 4 elegibles con $\ge 10$ asistencias verificadas y 1 con inclusión confirmada explícitamente.
- **Pérdidas sin duplicación**: 26 excluidos (`1` retiro, `1` par incompleto y `24` por asistencia insuficiente como motivo principal; en conteo concurrente figuran `26` casos con asistencia insuficiente).
- **Pretest en incluidos vs. excluidos**: incluidos $n = 4$ (media `PAAR` $64,500$), excluidos con pretest autorizado disponible $n = 25$ (media `PAAR` $78,080$).

## Comandos de ejecución

```sh
# Pruebas unitarias independientes del motor (AE-01..AE-10, AE-15, AE-16)
uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q --tb=short tests/test_statistical_engine.py

# Pruebas de integración API + reproducibilidad ZIP (AE-11..AE-13)
AUSUBEL_ANALYSIS_EVIDENCE=.local/qa-phase6/demo \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q --tb=short tests/test_statistical_lab.py

# Pruebas en HTTPS institucional
AUSUBEL_TEST_ORIGIN=https://localhost:4443 AUSUBEL_ANALYSIS_EVIDENCE=.local/qa-phase6/tls \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q --tb=short tests/test_statistical_lab.py

# Pruebas de navegador (AE-14)
AUSUBEL_SCREENSHOT_DIR=.local/qa-phase6/screens \
  uv run --no-project --python 3.12 --with-requirements tests/requirements.txt \
  pytest -q --tb=short tests/test_statistical_browser.py
```

[Análisis estadístico](STATISTICAL_ANALYSIS.md) · [Plan de pruebas](TEST_PLAN.md) · [Avance](PROGRESS.md)
