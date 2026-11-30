# Análisis estadístico y protocolo inferencial

Este documento describe el motor estadístico determinista implementado en `backend/app/research/analysis/` para evaluar estudios del protocolo `G: O1 → X → O2` de la I.E.P. David Paul Ausubel (Piura, 2026). Todos los cálculos numéricos, supuestos, decisiones preliminares y formatos de salida proceden de funciones matemáticas deterministas en NumPy y SciPy; ningún modelo de lenguaje participa en cálculos estadísticos ni en decisiones de hipótesis.

## Alcance metodológico

- **Estudio previsto**: *Implementación de un Tutor Virtual para el aprendizaje autorregulado de estudiantes de educación secundaria de una institución educativa privada, Piura 2026*.
- **Diseño**: cuantitativo aplicado, método hipotético-deductivo y diseño preexperimental de un solo grupo (`G: O1 → X → O2`), con muestra experimental prevista de 30 estudiantes e intervención de 12 sesiones en seis semanas.
- **Límites**: al carecer de grupo de control, el análisis es comparativo intrasujeto y de validez local; los contrastes significativos no demuestran causalidad estricta ni autorizan generalización poblacional.

## Preparación de datos y depuración (`preparation.py`)

La función `snapshot` construye un conjunto analítico cerrado e inmutable por estudio, cohorte y perfil:

1. **Criterios de elegibilidad**: mismo estudio, misma cohorte experimental de demostración, participante activo con autorización institucional, de representante y asentimiento vigentes, versiones y reglas idénticas entre pretest (`O1`) y postest (`O2`), pretest completo, postest completo y al menos 10 asistencias verificadas como `present` sobre las 12 sesiones programadas (`held`).
2. **Descarte por pares completos**: no se imputan reactivos faltantes ni se reemplazan por promedios. Los registros excluidos permanecen persistidos y auditables.
3. **Flujo sin duplicación**: se distinguen `registered`, `authorized`, `pre_complete`, `post_complete`, `complete_pairs`, `authorized_pairs`, `attendance_sufficient`, `eligible`, `confirmed`, `included` y `excluded`. Cuando coexisten motivos de exclusión (`withdrawn`, `authorization_pending`, `version_mismatch`, `missing_pair`, `insufficient_attendance`, `methodological_review`, `decision_pending`), el conteo principal asigna el primer motivo según jerarquía y el conteo concurrente conserva todos los motivos por persona.
4. **Comparación de pérdidas**: cuando existe puntaje `PAAR` pretest autorizado en participantes excluidos, se calculan descriptivos comparativos frente al grupo incluido sin asumir pérdida completamente aleatoria.
5. **Análisis principal vs. sensibilidad**: la opción `inclusion="eligible"` o `"confirmed"` define el conjunto principal; si existe una excepción de calendario registrada (`intervention_exception`), la opción `sensitivity=True` agrega un análisis descriptivo complementario separado sin alterar el criterio principal de 10 de 12 asistencias.

## Variables, descriptivos y variación porcentual (`engine.py`)

- **Variables**: puntuación global `PAAR` (24–120), tres dimensiones (`Planificación`, `Ejecución y monitoreo`, `Autorreflexión`, 8–40) y seis indicadores exploratorios (`NFME`, `EGOT`, `FAMM`, `CVAP`, `NAAC`, `REAF`, 4–20).
- **Diferencias individuales**: $D_i = O_{2i} - O_{1i}$ calculadas siempre sobre los mismos pares incluidos, con conteo de diferencias positivas, negativas e iguales a cero.
- **Convenciones descriptivas**:
  - Desviación estándar y varianza muestrales con `ddof=1` (cuando $n \le 1$ se devuelven `null`).
  - Cuartiles $Q_1$, mediana y $Q_3$ mediante interpolación lineal (`numpy.quantile(..., method="linear")`), y rango intercuartílico $\text{RIC} = Q_3 - Q_1$.
  - El redondeo se aplica exclusivamente en tablas visuales e informes; los valores internos conservan precisión de punto flotante IEEE-754.
- **Baremos**: indicadores (Bajo 4–9, Medio 10–15, Alto 16–20) y `PAAR` global (Bajo 24–55, Medio 56–88, Alto 89–120), con tablas de frecuencias absolutas/relativas y matriz de transición $3 \times 3$ emparejada. No se generan baremos para dimensiones sin aprobación metodológica.
- **Variación porcentual**:

$$\Delta\% = \frac{\bar{X}_{O2} - \bar{X}_{O1}}{\bar{X}_{O1}} \times 100$$

  Se presenta separada de la diferencia absoluta de medias y del tamaño del efecto, sin interpretarla como significación estadística ni porcentaje de efectividad causal.

## Evaluación de supuestos (`assumptions`)

La normalidad se evalúa sobre las diferencias $D_i$ (nunca sobre `O1` y `O2` por separado como criterio principal) con $\alpha = 0,05$:

- **Shapiro–Wilk** (`scipy.stats.shapiro`): registra $n$, estadístico $W$ y valor $p$. Si $p > 0,05$, *no se rechaza* la normalidad (sin afirmar demostración de normalidad); si $p \le 0,05$, existe evidencia contra la normalidad. Con $n < 3$ el estado es `insufficient`; con diferencias constantes ($\min = \max$) es `constant`.
- **Gráficos y atípicos**: histograma de diferencias (regla de `sturges`), gráfico Q–Q con cuantiles normales teóricos $\Phi^{-1}\left(\frac{i + 0,625}{n + 0,25}\right)$, diagrama de caja con bigotes a $1,5 \times \text{RIC}$ y detección descriptiva de atípicos, los cuales **se retienen** en el conjunto y emiten la advertencia `outliers_retained`.
- **Asimetría**: sesgo muestral (`scipy.stats.skew(..., bias=False)`) y asimetría cuartílica $(Q_3 + Q_1 - 2\cdot\text{Mediana})/\text{RIC}$. Si $|\text{sesgo}| \ge 1$ o $|\text{asimetría cuartílica}| \ge 0,5$, se activa `asymmetry_review`.

## Matriz de hipótesis, pruebas inferenciales y tamaños del efecto

La matriz principal contrasta cuatro hipótesis bilaterales ($\alpha = 0,05$): `HG` (`PAAR`), `HE01` (`Planificación`), `HE02` (`Ejecución y monitoreo`) y `HE03` (`Autorreflexión`), conservando los seis indicadores como análisis exploratorios.

| Prueba | Condición | Estadístico y cálculo | Tamaño del efecto |
|---|---|---|---|
| **t pareada bilateral** | `method="t"` o `auto` con normalidad no rechazada | $gl = n - 1$, $EE = \frac{s_D}{\sqrt{n}}$, $t = \frac{\bar{D}}{EE}$, $p = 2 \cdot P(T_{gl} \ge |t|)$, IC 95 % con $t_{0,975, gl}$. Si $s_D = 0$ o $n < 2$, resultados en `null`. | $d_z = \frac{\bar{D}}{s_D}$ con signo. Referencias orientativas: $0,20$ (pequeño), $0,50$ (mediano), $0,80$ (grande). |
| **Wilcoxon bilateral** | `method="wilcoxon"` o `auto` con Shapiro $p \le 0,05$ | Excluye $D_i = 0$ antes de ordenar $|D_i|$ con rango promedio en empates. $W = \min(T^+, T^-)$. Si `wilcoxon="auto"` y $n_{\neq 0} \le 50$, usa distribución condicional exacta sobre los rangos medios (`exact_conditional`); con `asymptotic` o $n_{\neq 0} > 50$ usa aproximación normal (`scipy.stats.wilcoxon`), con corrección por continuidad opcional. | $r = \frac{|Z|}{\sqrt{n_{\neq 0}}}$ solo cuando existe $Z$ asintótico compatible; la dirección proviene del signo de la suma de rangos. Bajo método exacto condicional, $r$ queda no disponible. Referencias: $0,10$, $0,30$, $0,50$. |

### Reglas de decisión y comparaciones múltiples

- `hypothesis()` distingue: `insufficient` ($n < 3$), `not_calculable` ($p$ indefinido), `assumptions_review` (atípicos retenidos, asimetría bajo Wilcoxon, normalidad rechazada con $t$ forzada, o aproximación asintótica con $n_{\neq 0} < 20$), `method_review` (discrepancia entre $p < 0,05$ y $|Z| > 1,96$ en aproximación normal), `not_rejected` ($p \ge 0,05$), `favorable` ($p < 0,05$ y cambio neto positivo) y `unfavorable` ($p < 0,05$ y cambio neto negativo).
- **Corrección de Holm**: se calcula sobre los cuatro contrastes principales (`family_size=4`) como análisis complementario de sensibilidad sin sustituir el criterio principal $\alpha = 0,05$.

## Variable independiente: TCRF, latencia y SUS

- **TCRF local**: $\text{TCRF} = (\text{casos aprobados} / 18) \times 100$. Separa explícitamente los casos `passed`, `partial` (`CP-18`), `intermittent` (`CP-08`), `failed`, `omitted` e `institutional`.
- **Latencias**: agrupa por estado térmico del modelo (`cold`, `warm`) y carga (`sequential`, `concurrent`, `distributed`), reportando total de solicitudes, exitosas, rechazadas, errores, timeouts, tasa de rechazo, disponibilidad, media, mediana, desviación estándar, p95 (`method="linear"`) y máximo sobre solicitudes válidas.
- **SUS**: aplica el criterio previsto $\text{SUS} > 68$ diferenciando respuestas válidas e incompletas, con media, mediana, DE, rango e IC 95 % descriptivo.

## Diferencias respecto a IBM SPSS

La sintaxis `analisis.sps` exportada en el paquete reproducible usa `EXAMINE`, `T-TEST PAIRS` y `NPAR TESTS /WILCOXON`. Pueden existir diferencias menores frente a la salida de IBM SPSS debido a:

1. **Método exacto de Wilcoxon**: `engine.py` calcula el valor $p$ exacto condicional por programación dinámica sobre los rangos medios observados (conservando empates) hasta $n_{\neq 0} \le 50$, mientras `NPAR TESTS /WILCOXON` en SPSS utiliza por defecto la aproximación normal asintótica (salvo módulo Exact Tests).
2. **Cuartiles**: el motor fija interpolación lineal (`method="linear"`), equivalente al percentil `AVE` / `R-7` (NumPy/SciPy por defecto), mientras SPSS `FREQUENCIES` / `EXAMINE` emplea por defecto `HAVER` (promedio ponderado $R$-6).
3. **Referencia oficial del informe**: `reproduce.py` y `motor.py` constituyen la referencia numérica exacta para auditar los resultados congelados.

[Validación estadística](STATISTICAL_VALIDATION.md) · [Informes](REPORTS.md) · [Reproducibilidad](REPRODUCIBILITY.md)
