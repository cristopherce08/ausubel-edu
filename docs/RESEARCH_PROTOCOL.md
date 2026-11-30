# Centro de Investigación y protocolo O1 → X → O2

**Estudio previsto**. Implementación de un Tutor Virtual para el aprendizaje autorregulado de estudiantes de educación secundaria de una institución educativa privada, Piura 2026. Institución I.E.P. David Paul Ausubel. Enfoque cuantitativo aplicado, método hipotético-deductivo y diseño preexperimental de un grupo, comparativo intrasujeto y de validez local.

La población de referencia es 560. Se prevén 25 participantes para el piloto y 30 estudiantes de cuarto para el grupo experimental. El calendario prevé seis semanas, dos sesiones semanales y 45 minutos por sesión. Estos valores se guardan como planificación y los registros aparecen solo con altas y aplicaciones explícitas.

```mermaid
stateDiagram-v2
  [*] --> Borrador
  Borrador --> Preparacion
  Preparacion --> Validacion: versión publicada para revisión
  Validacion --> Piloto: PAAR con juicio completo y decisión registrada
  Piloto --> Preparado: cierre del piloto y revisión de resultados
  Preparado --> Pretest: calendario y autorizaciones
  Pretest --> Intervencion: O1 cerrado con respuestas completas
  Intervencion --> Postest: cierre del calendario y excepción documentada si hay cancelaciones
  Postest --> Cerrado: O2 y SUS cerrados
  Cerrado --> Archivado
```

## Aplicación y separación

- Un protocolo en preparación institucional admite configuración de cohortes previstas. La incorporación, las autorizaciones y exportaciones con participantes reales permanecen bloqueadas por el servidor.
- Los recorridos ficticios de piloto y experimento tienen cohortes de tipo demostración diferentes, con matrículas sintéticas independientes. La clave compuesta de asignación impide responder en aplicaciones de otro grupo. Un código corresponde a una persona seudonimizada.
- La autorización institucional, el consentimiento del representante y el asentimiento se registran de forma independiente. Para activación se consultan los tres registros vigentes. Las referencias cifradas apuntan a expedientes custodiados fuera del repositorio. Las fichas y el Anexo 7 quedan fuera del sistema.
- La aplicación pasa de preparada a abierta y luego cerrada o anulada. Un cierre bloquea cambios ordinarios. Reponer una aplicación anulada crea otra fila con su historia propia. Cada estudiante puede guardar un borrador y confirmar el envío sin ayuda del tutor. O1 y O2 usan instrucciones y versión idénticas. El backend rechaza emparejar versiones diferentes.
- Intervención consulta el calendario de la fase 4. El cálculo usa la última revisión docente por estudiante y sesión. El responsable puede registrar una excepción de demostración tras el cierre de todas las fechas si hay cancelaciones. Las fechas pendientes impiden abrir el postest. La asistencia mínima es 10 de 12. El sistema conserva a las personas con pares incompletos o asistencia insuficiente en la matriz de completitud. El retiro revoca el acceso y excluye el participante de futuras exportaciones de respuestas.

## Matriz de operacionalización

| Variable | Dimensión o indicador | Fuente |
|---|---|---|
| Aprendizaje autorregulado | Planificación con NFME y EGOT | Reactivos 1–4 y 5–8 |
| Aprendizaje autorregulado | Ejecución y monitoreo con FAMM y CVAP | Reactivos 9–12 y 13–16 |
| Aprendizaje autorregulado | Autorreflexión con NAAC y REAF | Reactivos 17–20 y 21–24 |
| Tutor Virtual | Personalización, retroalimentación adaptativa e interacción | CP-01 a CP-18, latencia de extremo a extremo y SUS |

## Inclusión y análisis

La elegibilidad calculada exige autorizaciones vigentes, O1 y O2 presentados con igual versión y al menos diez presencias revisadas. La decisión analítica exige acción explícita y queda registrada junto con los hechos que la justifican. El CSV de pares incluye los pares técnicamente completos y permite distinguir elegibilidad y decisión. Las diferencias se calculan como postest menos pretest.

Método de significación de Aiken, adaptación final, criterios de exclusión extraordinaria, tratamiento del retiro y aprobación psicométrica requieren acuerdo metodológico. En el próximo bloque se analizarán la distribución de las diferencias, t emparejada o Wilcoxon, tamaños del efecto e intervalos. El grupo único ofrece una estimación de cambio local con amenazas de maduración, historia, efecto de prueba y pérdidas de seguimiento.

[Instrumentos](INSTRUMENTS.md) · [Datos y exportaciones](DATA_DICTIONARY.md) · [Seguridad](SECURITY.md)
