# Instrumentos y versiones

El catálogo admite cuestionario de aprendizaje autorregulado, SUS, ficha de juicio de expertos y lista de verificación técnica. Cada estudio crea su catálogo propio. Los reactivos de los ensayos son originales, sintéticos y están marcados como **Instrumento de demostración no validado**.

## Preparar una versión

1. En Instrumentos, crea una entrada y selecciona su tipo.
2. Escribe los reactivos o importa un TXT UTF-8 con un enunciado por línea. Registra instrucciones, idioma, procedencia bibliográfica y escala de expertos. PAAR requiere 24 reactivos, SUS 10 y la lista técnica 18.
3. Conserva el borrador hasta revisar texto, orden y opciones. La primera transición genera una huella SHA-256 de la definición y bloquea su edición. Una corrección requiere crear otra versión.
4. Registra un código por evaluador y sus calificaciones por reactivo y criterio. La versión PAAR sintética avanza al ensayo piloto únicamente tras registrar cinco fichas y una referencia de decisión.
5. Cierra la aplicación piloto, consulta su confiabilidad y registra la revisión. El flujo sintético usa este estado para continuar hacia O1 y O2 con la misma versión.

```mermaid
flowchart LR
  D[Borrador editable] --> R[En revisión con huella]
  R --> E[Juicio de expertos]
  E --> P[Apta para piloto por decisión registrada]
  P --> C[Piloto cerrado y revisado]
  C --> A[Aprobación institucional futura]
  C --> F[Recorrido de demostración]
  R --> N[Crear otra versión para cambiar reactivos]
  C --> T[Retiro de la versión]
```

| Tipo | Estructura | Evidencia de aprobación |
|---|---|---|
| PAAR | 24 reactivos en seis indicadores y tres dimensiones. Frecuencia de 1 a 5. | Importar la adaptación autorizada y confirmar su procedencia. La redacción sintética de laboratorio pertenece al proyecto de software. |
| SUS | 10 reactivos con polaridad por posición. Acuerdo de 1 a 5 en español. | La redacción definitiva y la versión española requieren aprobación expresa. |
| Ficha de expertos | Criterios configurables con categorías enteras consecutivas y observación cifrada por evaluador. | La ficha y criterios finales requieren acuerdo metodológico. |
| Lista técnica | 18 casos CP-01 a CP-18, agrupados en HU-01 a HU-06. | El TCRF toma la revisión vigente de cada caso para una versión técnica. |

Los baremos por dimensión permanecen vacíos hasta registrar límites enteros y una referencia de aprobación. Las respuestas guardan su orden y versión. El identificador individual de reactivo se deriva de la versión y su posición. Durante el postest la aplicación muestra reactivos sin preselección y mantiene oculto el contenido de las respuestas del pretest.

[Investigación](RESEARCH_PROTOCOL.md) · [Puntuación](SCORING.md)
