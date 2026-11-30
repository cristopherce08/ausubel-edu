# Puntuación y verificación reproducible

El backend ejecuta las reglas deterministas `2026-01`. Una respuesta se puntúa una vez, al enviarse completa. El resultado se cifra con la respuesta original y queda ligado a la versión y su huella. El estudiante recibe estado de envío y número de reactivos guardados. El Tutor Ausubel carece de acceso a las respuestas.

| Nivel | Cálculo | Rango | Baremo |
|---|---|---|---|
| NFME, EGOT, FAMM, CVAP, NAAC, REAF | Suma de cuatro reactivos. Porcentaje = directo / 20 × 100. | 4–20 | Bajo 4–9, medio 10–15, alto 16–20 |
| Planificación, ejecución, autorreflexión | Suma de ocho reactivos. Porcentaje = directo / 40 × 100. | 8–40 | Opcional según referencia de aprobación |
| PAAR global | Suma no ponderada de 24 reactivos. Porcentaje = directo / 120 × 100. | 24–120 | Bajo 24–55, medio 56–88, alto 89–120 |

Los baremos usan enteros. Un registro incompleto conserva valores existentes y queda sin puntuación global. El campo de porcentaje del cuestionario expresa proporción del máximo.

## V de Aiken

Para cada reactivo y criterio se calcula `V = Σ(r − l) / [n(c − 1)]`, con `l` como mínimo y `c` como cantidad de categorías consecutivas. Con 1–5 y cinco jueces que registran 5, 4, 5, 4 y 3, el numerador es 16 y el denominador 20, por lo que V = 0,80. Con menos jueces se muestra el coeficiente disponible y se deja sin evaluar el criterio previsto. La aptitud sigue siendo una decisión documentada.

El método propuesto para muestras pequeñas es una cola superior exacta del total de `n` contribuciones discretas, bajo un modelo nulo de calificaciones independientes equiprobables entre 0 y `c − 1`. Se considerará el tratamiento de múltiples reactivos y criterios antes de confirmar el contraste `p < 0,05`. La aplicación deja `p` vacío hasta esa aprobación. [Aiken, 1985](https://doi.org/10.1177/0013164485451012)

## Alfa de Cronbach

Para los casos completos disponibles se aplica `α = k/(k − 1) × [1 − Σ var(ítem) / var(total)]` con varianzas muestrales. Para los tres casos `(1,1,2), (2,2,3), (3,2,4)`, las varianzas de ítem son `1, 1/3, 1` y la varianza del total es `19/3`. Alfa es `18/19 ≈ 0,9474`. El caso incompleto se cuenta aparte. Si hay menos de dos casos completos o la varianza total es nula, alfa queda sin valor. Se conservan valores negativos legítimos. Se informa el global y las tres dimensiones con el mismo conjunto de casos completos. La meta del proyecto es α ≥ 0,80 y requiere revisión del equipo. [Cronbach, 1951](https://doi.org/10.1007/BF02310555)

## SUS y validación técnica

SUS suma `respuesta − 1` en posiciones impares y `5 − respuesta` en posiciones pares. La suma se multiplica por 2,5 para obtener un puntaje de 0 a 100. Diez respuestas de 3 producen 50. La meta usa la desigualdad estricta `> 68`. Los puntajes posibles avanzan de 2,5 en 2,5. [Brooke, 1996](https://www.taylorfrancis.com/chapters/edit/10.1201/9781498710411-35/sus-quick-dirty-usability-scale-john-brooke)

TCRF cuenta los CP aprobados de la versión técnica seleccionada sobre 18. CP parciales, pendientes y fallidos permanecen fuera del numerador. La media de respuesta usa latencia completa válida. Cada grupo por temperatura del modelo y carga conserva el número total de intentos, descartes, errores y timeouts. La media y el criterio de 3000 ms se interpretan junto con la cantidad de rechazos.

[Plan de pruebas](TEST_PLAN.md) · [Diccionario de datos](DATA_DICTIONARY.md)
