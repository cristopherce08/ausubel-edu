# Manual del Investigador

*Protocolo científico, validación psicométrica, laboratorio estadístico reproducible y evaluación del tutor*

El portal investigador centraliza el protocolo preexperimental `G: O1 -> X -> O2`, la validación de instrumentos, las pruebas piloto y el Laboratorio Estadístico reproducible. En la versión actual `1.0.0-rc.1`, toda ejecución real permanece bloqueada en backend hasta completar la autorización institucional.

## 1. Centro de Investigación y ciclo de estados del protocolo

Desde **Centro de Investigación** gestionas estudios sintéticos de demostración (`Borrador` -> `Preparación` -> `Validación` -> `Piloto` -> `Preparado` -> `Pretest` -> `Intervención` -> `Postest` -> `Cerrado` -> `Archivado`).

La plataforma bloquea saltos fuera de secuencia, exige autorización institucional verificada + consentimiento de representante + asentimiento del participante, e impide exportaciones de estudios no sintéticos.

![Vista principal del Centro de Investigación con secuencia protocolar y operacionalización.](assets/manuales/inv-centro.png)
*Vista principal del Centro de Investigación con secuencia protocolar y operacionalización.*

## 2. Versiones de instrumentos, V de Aiken y Alfa de Cronbach

Las versiones `PAAR` y `SUS` generan huella `SHA-256` al pasar a revisión e impiden modificaciones posteriores. En **Juicio de expertos** se calcula la **V de Aiken** por criterio y reactivo; en **Piloto**, el **Alfa de Cronbach** global y por dimensión antes de autorizar el pretest.

![Registro de jueces expertos y cálculo automático de V de Aiken.](assets/manuales/inv-expertos.png)
*Registro de jueces expertos y cálculo automático de V de Aiken.*

## 3. Laboratorio estadístico y reproducibilidad

Al cerrar un estudio, el **Laboratorio estadístico** depura pares completos con `>= 10/12` asistencias sin imputar faltantes y ejecuta normalidad de Shapiro–Wilk sobre diferencias $D$, prueba `t` pareada ($d_z$), prueba de Wilcoxon bilateral ($r$ de Rosenthal), ajuste de Holm como sensibilidad, gráficos SVG e indicadores técnicos (`TCRF`, latencias, `SUS`).

Cada corrida congela entrada, código del motor, resultados e informe PDF cifrados con AES-256-GCM y permite descargar el paquete `.zip` con `reproduce.py` y sintaxis SPSS (sin ejecución SPSS automática en local).

| Escenario demo verificado | Propósito analítico | Resultado observado |
| --- | --- | --- |
| Semilla 20261130 | Flujo completo persistido (29 pares / 4 elegibles) | Depuración sin duplicar pérdidas; SHA-256 reproducible |
| Escenario A | Muestra completa elegible n = 30 | 30/30 incluidos, paired_t, dz = 10.78, favorable |
| Escenario B | Exclusión y trazabilidad (n = 12 -> 4 elegibles) | 8 excluidos detallados + bloqueo 409 versión postest |
| Escenario C | Contrastes con positivos, negativos y empates (n = 14) | 8 positivos, 3 negativos, 3 ceros; exacto condicional Wilcoxon |
| Escenario D | Caso límite: cambio cero y varianza nula (n = 3) | Estado not_calculable con avisos small_sample y constant_differences |

![Pestaña Preparación y depuración e inclusión del Laboratorio estadístico.](assets/manuales/inv-depuracion.png)
*Pestaña Preparación y depuración e inclusión del Laboratorio estadístico.*

## 4. Supuestos, contrastes e informes congelados

Las pestañas **Descriptivos**, **Supuestos**, **Hipótesis**, **Tamaños del efecto**, **Evaluación tecnológica** e **Informes e historial** permiten verificar diagnósticos visuales y registrar revisiones metodológicas firmadas.

![Diagnóstico de normalidad, asimetría y gráficos SVG en Laboratorio estadístico.](assets/manuales/inv-supuestos.png)
*Diagnóstico de normalidad, asimetría y gráficos SVG en Laboratorio estadístico.*

## 5. Laboratorio RAG y Laboratorio Pedagógico

En **Laboratorio RAG** y **Laboratorio pedagógico** evalúas consultas sintéticas por asignatura, tema, intención y nivel de pista, inspeccionando latencias desglosadas (cola, embedding, Qdrant, primer token y validación) y calificando con la rúbrica de 0 a 2 (ver también `docs/PEDAGOGICAL_VALIDATION.md` para la rúbrica docente de 11 criterios).

![Laboratorio pedagógico con telemetría desglosada y rúbrica evaluativa.](assets/manuales/inv-pedagogia.png)
*Laboratorio pedagógico con telemetría desglosada y rúbrica evaluativa.*
