# Protocolo de investigación

El diseño previsto es preexperimental con un solo grupo, `O1 → X → O2`. La población de referencia es de 560 estudiantes. La muestra prevista es de 30 estudiantes de cuarto año de secundaria. El protocolo plantea 12 sesiones de intervención y un análisis de asistencia mínima de 10 de 12 sesiones.

## Aprendizaje autorregulado

La plantilla del instrumento contempla 24 ítems con escala de 1 a 5. Los enunciados se incorporarán desde la versión aprobada por el equipo de investigación. Las versiones provisionales se identificarán en la interfaz y en las exportaciones.

| Dimensión | Indicador | Ítems |
|---|---|---|
| Planificación | NFME · Nivel de formulación de metas de estudio | 1–4 |
| Planificación | EGOT · Eficacia en gestión y organización temporal | 5–8 |
| Ejecución y monitoreo | FAMM · Frecuencia de automonitorización metacognitiva | 9–12 |
| Ejecución y monitoreo | CVAP · Control volitivo y ajuste procedimental | 13–16 |
| Autorreflexión | NAAC · Nivel de autoevaluación y atribución causal | 17–20 |
| Autorreflexión | REAF · Reorientación estratégica adaptativa futura | 21–24 |

Rangos por suma directa de respuestas completas. Cada indicador puntúa de 4 a 20, cada dimensión de 8 a 40 y el total de 24 a 120. Las reglas de puntuación se fijarán por versión. Si la versión aprobada contempla ítems invertidos, se registrará su transformación.

## Revisión y validación

1. Registrar la versión del borrador, sus ítems y criterios de revisión.
2. Registrar calificaciones de cinco expertos. Calcular V de Aiken por ítem y criterio con la escala declarada. Documentar el criterio de interpretación y las revisiones. [Aiken (1985)](https://doi.org/10.1177/0013164485451012).
3. Registrar el piloto previsto de 25 estudiantes en un conjunto separado. Calcular alfa de Cronbach según la regla de puntuación y el tratamiento de faltantes documentados. Reportar el número de casos y la versión aplicada. [Cronbach (1951)](https://doi.org/10.1007/BF02310555).
4. Documentar aprobación, fecha y responsable. Las aplicaciones experimentales quedan vinculadas a una versión aprobada e inmutable.

## Indicadores del tutor

Se evalúan personalización y adaptabilidad, retroalimentación adaptativa e interacción y acompañamiento.

| Medida | Cálculo previsto | Criterio |
|---|---|---|
| TCRF | Casos aprobados con evidencia ÷ 18 × 100. Registrar pendientes, fallas y versión por separado. | 100 % y 18 casos aprobados |
| Tiempo medio de respuesta | Promedio del tiempo entre consulta válida y primera orientación validada. Publicar también duración total, tamaño de muestra, errores y latencia en arranque frío. Confirmar esta definición con el equipo de investigación. | ≤ 3 s |
| SUS | Por respuesta completa, sumar ítems impares menos 1 e ítems pares como 5 menos la respuesta. Multiplicar la suma por 2,5. Reportar promedio, dispersión y número de respuestas. | > 68 |

El cálculo de SUS corresponde al instrumento de diez ítems de [Brooke (1996)](https://www.taylorfrancis.com/chapters/edit/10.1201/9781498710411-35/sus-quick-dirty-usability-scale-john-brooke). Los valores de la columna de criterio son metas del proyecto. La comprobación de disponibilidad técnica de la fase 1 queda fuera de estas mediciones.

## Análisis y exportación

- Exportar CSV UTF-8 con encabezados estables para SPSS y Python, identificador seudonimizado, código de versión, cohorte, asistencia, y puntajes O1 y O2 por indicador, dimensión y total.
- Incluir `paired_complete`, `attendance_eligible` y diferencias `post - pre`. Registrar los motivos de exclusión y el número de pares completos. Reportar el efecto de aplicar el umbral de asistencia.
- Mostrar frecuencias y descriptivos de puntajes y cambios. Aplicar Shapiro–Wilk a las diferencias. Usar la t emparejada si proceden sus supuestos. Considerar Wilcoxon de rangos con signo cuando corresponda, documentando simetría, empates y ceros.
- Reportar tamaños de efecto adecuados al análisis, por ejemplo, `d_z` para t emparejada y correlación biserial de rangos para Wilcoxon, con intervalos cuando procedan.
- Interpretar el cambio observado dentro de la muestra. Maduración, historia, efecto de prueba y pérdidas de seguimiento son amenazas al diseño. El grupo único limita inferencias causales y generalización.

## Indicadores de uso de la fase 3

Se conservan por separado los tiempos de fase, la actividad estimada por interacción, las pausas, el progreso de pasos, las consultas y los autorreportes de comprensión. Se interpretan como registros de proceso. Los indicadores NFME, EGOT y los demás puntajes del cuestionario se obtendrán con los instrumentos aprobados.

El banco técnico usa materiales y consultas sintéticos, sin participantes reales. Se reporta el primer token interno, la duración de generación y la orientación validada de extremo a extremo. Las comparaciones distinguen arranque frío, serie caliente y tandas concurrentes. La decisión sobre el umbral de tres segundos emplea la métrica completa acordada para la intervención. [Plan de pruebas](TEST_PLAN.md).

## Protocolo y alcance de la fase 4

La configuración permite guardar el calendario sintético de una sección de cuarto de secundaria. La muestra prevista es 30 estudiantes, con dos sesiones semanales durante seis semanas. Cada fecha del calendario representa 45 minutos de protocolo. Las sesiones demo conservan sus duraciones abreviadas.

La asistencia mínima prevista para análisis es 10 de 12. El recuento considera la revisión vigente con estado presente. La vista indica cuántas fechas corresponden a las asignaciones del docente y muestra el criterio completo cuando hay cobertura de doce. La revisión diferencia presencia, ausencia, interrupción, incompletitud, incidencia técnica y estado pendiente. Una sesión iniciada aporta un evento del sistema. La decisión de asistencia corresponde al docente y se conserva con autoría y evidencia. Las excepciones documentan ajustes y conservan la secuencia obligatoria de fases.

Las escalas diarias de autorreflexión representan percepciones declaradas. Las medidas de uso registran interacción con la plataforma. Los instrumentos de pretest, postest, SUS y los indicadores NFME y EGOT quedan para la siguiente fase. La validación pedagógica humana y la autorización para habilitar una cohorte real están pendientes.

## Operación científica de la fase 5

El Centro de Investigación registra la separación entre verificación técnica, juicio de expertos, confiabilidad piloto y aprobación de versiones. Las reglas se ejecutan en código determinista y la aplicación conserva los valores originales. La comparación O1/O2 usa una única versión para el mismo código. Consulta los [instrumentos](INSTRUMENTS.md), las [reglas](SCORING.md), el [protocolo](RESEARCH_PROTOCOL.md) y el [diccionario](DATA_DICTIONARY.md).
