# Avance de Ausubel Edu

## Fase 7 · Estabilización, seguridad, optimización y entrega (`1.0.0-rc.1`)

- **Actualización tecnológica:** migración controlada de Angular 20 a **Angular 21 LTS** (`21.2.26` / CLI `21.2.31`, Node `v24.21.0`, TypeScript `5.9.3`) en la rama `chore/angular-21`, integrada en `main` con `0 vulnerabilities` en `npm audit --omit=dev`.
- **Concurrencia y precalentamiento:** cola FIFO acotada (`2` inferencias simultáneas, `6` en espera, espera máxima `20 s`), desconexión y cancelación cooperativas, estados SSE reales en la interfaz de estudio/laboratorio y precalentamiento sintético (`GET /api/health/tutor`, `POST /api/health/preheat`) visible en `#servicios`.
- **Estabilidad `CP-08` y benchmark local:** ampliación acotada de reintentos ante compuertas `unsupported`/`citation`/`question` sin reducir umbral (`0.47`), caché LRU de embeddings en caliente (`keep_alive=10m`), `36/36` ensayos iniciales exitosos en 3 áreas y 4 niveles de pista; media `2154,5 ms` (`30/30`) en carga distribuida y documentadas las cotas de arranque en frío (`3337 ms`) y ráfagas (`c=4`: `3164,8 ms`, `c=8`: `5531,2 ms`) en [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md).
- **Seguridad, claves, retención y respaldo consolidado:** cifrado histórico AES-256-GCM de `tutor_turns` y `tutor_turn_sources` (`20261130_0010`), anillos de claves versionados (`v1`/`AK2`) en [`phase4-keys.py`](../scripts/phase4-keys.py), retención técnica configurable por vista previa (`retention.py`) y respaldo consolidado con Qdrant + PostgreSQL + `/app/storage` + manifiesto SHA-256 verificado en restauración aislada (`demo` e `institutional`).
- **Accesibilidad, escenarios, sustentación y manuales:** corrección de contención móvil en tablas administrativas, `47/47` controles desktop/móvil aprobados (`0 px` overflow), escenarios sintéticos independientes `A`–`D` preservando la semilla `20261130`, modo sustentación exclusivo de `demo`, `18/18` casos `CP` (`100 %` local) en HTTP y HTTPS, 6 manuales compilados en MD/PDF y paquete candidato `1.0.0-rc.1`. El detalle de ejecución consta en [`FINAL_VALIDATION.md`](FINAL_VALIDATION.md) y la matriz de habilitación en [`DEPLOYMENT_READINESS.md`](DEPLOYMENT_READINESS.md).

## Fase 6 · 30 de noviembre de 2026

El Laboratorio Estadístico incorpora depuración sin duplicación de pérdidas, estadística descriptiva, distribuciones de frecuencias y matrices de transición, Shapiro–Wilk sobre diferencias, `t` pareada, rangos con signo de Wilcoxon (exacto condicional hasta 50 pares no nulos y aproximación normal asintótica), tamaños del efecto ($d_z$ y $r$ de Rosenthal), variación porcentual, matriz de hipótesis (`HG`, `HE01`–`HE03`) con sensibilidad de Holm, integración técnica/SUS, informes PDF deterministas (`reportlab==5.1.2`), paquete reproducible con `reproduce.py`, sintaxis SPSS (`analisis.sps`), revisiones metodológicas y trazabilidad criptográfica en PostgreSQL. El backend publica API `0.6.0` y la migración `20261130_0009` añade `research_statistical_runs` y `research_statistical_reviews`. La ruta `/espacio/researcher/estadistica` integra siete áreas interactivas con gráficos SVG nativos alineados a la identidad de Ausubel Edu.

### Escenario sintético verificado (semilla `20261130`)

| Aspecto | Resultado observado sobre persistencia |
|---|---|
| Flujo de registros (`demo`) | 30 registrados, 29 autorizados, 30 pretest completos, 29 postest completos, 29 pares completos, 28 pares completos autorizados, 4 elegibles ($\ge 10$ asistencias verificadas), 1 con inclusión confirmada. |
| Pérdidas sin duplicación | 26 excluidos (`1` retiro, `1` par incompleto y `24` por asistencia insuficiente como motivo principal; `26` en conteo concurrente). PAAR pretest incluidos ($n = 4$, media `64,500`) vs. excluidos disponibles ($n = 25$, media `78,080`). |
| `HG` · `PAAR global` ($n = 4$) | O1 media `64,500` (DE `11,902`), O2 media `64,750` (DE `12,285`), D media `0,250` (DE `11,026`), $\Delta\% = +0,388\%$, Shapiro–Wilk $W = 0,944$ ($p = 0,679$), $t(3) = 0,045$ ($p = 0,967$, $p_{\text{Holm}} = 1,000$), $d_z = 0,023$, estado `assumptions_review` (muestra pequeña y atípico retenido). |
| `HE01` · `Planificación` ($n = 4$) | O1 media `19,750`, O2 media `20,000`, D `0,250`, $\Delta\% = +1,266\%$, $W = 0,939$ ($p = 0,647$), $t(3) = 0,136$ ($p = 0,901$), $d_z = 0,068$, `assumptions_review`. |
| `HE02` · `Ejecución y monitoreo` ($n = 4$) | O1 media `19,250`, O2 media `19,500`, D `0,250`, $\Delta\% = +1,299\%$, $W = 0,941$ ($p = 0,659$), $t(3) = 0,111$ ($p = 0,919$), $d_z = 0,056$, `assumptions_review`. |
| `HE03` · `Autorreflexión` ($n = 4$) | O1 media `25,500`, O2 media `25,250`, D `-0,250`, $\Delta\% = -0,980\%$, $W = 0,935$ ($p = 0,625$), $t(3) = -0,174$ ($p = 0,873$), $d_z = -0,087$, `assumptions_review`. |
| Baremos e indicadores | Transición `PAAR` ($n = 4$): `Bajo → Bajo: 1`, `Medio → Medio: 3`. Con `inclusion="confirmed"` ($n = 1$), decisión `insufficient`. Los seis indicadores permanecen como análisis exploratorios. |
| Variable independiente (`local-fases-04-05`) | TCRF local `88,889 %` (`16/18`; antecedente `CP-08` intermitente y `CP-18` parcial). Latencias: en frío `1/1` (`3003 ms > 3000 ms`), caliente concurrente `6/14` (`8` rechazos, media válida `1656,667 ms`), caliente distribuida `30/30` (`1742,533 ms`), caliente secuencial `1/1` (`1225 ms`). SUS ($n = 29$): media `51,466`, mediana `50,000`, DE `6,831`, rango `40–65`, IC 95 % `[48,867; 54,064]` (criterio `> 68` no alcanzado en demo). |

### Resolución de `CP-08`, incidencias corregidas y verificaciones

- **`CP-08`**: la auditoría de `tutor_generation_metrics` identificó 4 registros históricos con `outcome = unsupported_model` tras haber recuperado fragmentos válidos sobre umbral (`0,47`). Se añadió telemetría detallada y un reintento acotado sin historial previo en `backend/app/tutor/routes.py`, manteniendo sin cambios el umbral RAG y todas las puertas de salida. Las tres repeticiones finales (`cp08/final-1` a `final-3`) aprobaron en `11,59 s`, `13,50 s` y `12,38 s`; por la naturaleza no determinista de `Qwen3 4B`, se conserva vigilancia continua en protocolo.
- **`CP-18` y pendientes**: el aislamiento local entre perfiles, cifrado por campo, descarga sin disco (`Cache-Control: no-store`), bloqueo de cohortes reales/piloto y verificación continua de retiros (`verify_contributors`) están operativos. Siguen pendientes antes de usar datos reales la custodia/rotación de claves, política de retención de instantáneas tras retiro, cifrado histórico/volúmenes, habilitación institucional de exportaciones, validación psicométrica y actualización de Angular 20.
- **Incidencias corregidas en el cierre de fase**: se amplió la ventana acotada en `GET /api/planning/goals` para no truncar a 100 filas la agenda semanal tras acumular ensayos, se corrigió el formato de ticks pequeños sin `-0` en `AnalysisChartComponent`, se ajustaron anchos/etiquetas en español (`Var. %`, `Rechazos`, `Mediana`) e incluyeron anexos pretest/postest en `report.py`, y se actualizó la aserción de formato numérico `es-PE` en `test_statistical_browser.py`.
- **Verificaciones ejecutadas tras las últimas ediciones**:
  - `alembic check` sin divergencias en ambos perfiles.
  - `tests/test_statistical_engine.py` (`AE-01`..`AE-10`, `AE-15`, `AE-16`): **14 passed in 0.45s**.
  - `tests/test_statistical_lab.py` (`AE-11`..`AE-13`): **3 passed in 2.37s** (HTTP) y **3 passed in 1.71s** (HTTPS), verificando PDF de 7 páginas con marca sintética en todas las páginas, paquete ZIP y ejecución autónoma de `reproduce.py`.
  - `tests/test_statistical_browser.py` (`AE-14`): **1 passed in 3.71s** en Chrome (escritorio y móvil `390×875`, capturas `06-*.png` en `.local/qa-phase6/screens/`).
  - Regresión HTTP (`regresion-http.log`): **65 passed in 125.92s**. Regresión HTTPS (`regresion-tls.log`): **53 passed, 3 skipped in 50.39s**. `CP-08` repetido (`final-1`..`final-3`): **3/3 aprobadas**.

Documentación específica: [Análisis estadístico](STATISTICAL_ANALYSIS.md) · [Validación estadística](STATISTICAL_VALIDATION.md) · [Informes](REPORTS.md) · [Reproducibilidad](REPRODUCIBILITY.md).

## Fase 5 · 30 de noviembre de 2026

El Centro de Investigación incorpora estudios, permisos por estudio y cohorte, autorizaciones diferenciadas, instrumentos versionados, juicio de expertos, prueba piloto, O1, O2, SUS, validación técnica, matriz de pares y exportaciones. El backend publica API 0.5.0. Las revisiones `20261130_0007` y `20261130_0008` agregan quince tablas científicas y protegen las definiciones publicadas y las respuestas presentadas. La secuencia reutiliza el calendario y la asistencia de fase 4.

### Escenario verificado de demostración

| Evidencia | Resultado |
|---|---|
| Instrumentos | PAAR v1 y v2 con números y huellas distintos. El intento de editar v1 publicada fue rechazado. O2 rechazó la versión distinta. |
| Juicio de expertos | Cinco fichas ficticias. Pertinencia del primer reactivo V = 0,80. El valor p permaneció vacío. |
| Piloto | 25 registros ficticios. Alfa global 0,8651 con 24 casos completos y uno incompleto. |
| O1 y O2 | 30 códigos ficticios y 29 pares completos. Los cambios de PAAR fueron 10 positivos, 10 empates y 9 negativos. |
| Inclusión | Cuatro elegibles, 25 pares con asistencia insuficiente y un postest incompleto. El umbral conserva registros y la inclusión exige decisión explícita. |
| Ejemplo persistido de par | NFME 6 → 6 y PAAR 66 → 66, con doce asistencias revisadas en el ensayo. |
| Exportaciones | 13 CSV generados mediante la API real. Los archivos y metadatos se guardaron bajo `.local/qa-phase5/demo/`. |

Los valores anteriores comprueban el tratamiento de los datos sintéticos. Ninguna versión sintética adquiere aprobación psicométrica. El ensayo usa la semilla `20261130`. La incidencia y la excepción metodológica de un calendario cancelado se comprobaron por separado en HTTPS.

### Acceso, integridad y regresión

- Ambas bases pasaron `alembic check`. Las pruebas directas confirmaron cifrado, rechazo de cambios a versiones publicadas y respuestas presentadas, bloqueo de una asignación cruzada y protección CSV. La API devuelve 404 ante el estudio o exportación del otro perfil.
- La restauración temporal de respaldos de ambos perfiles recuperó el esquema `0008`, documentos verificados y respuestas científicas presentadas. El borrador científico sobrevivió al reinicio deliberado de FastAPI.
- La regresión anterior de CP-01 a CP-18 produjo 33 aprobadas y tres omitidas en HTTPS. En HTTP, 42 pasaron y CP-08 obtuvo una respuesta de evidencia insuficiente en una pista. CP-08 pasó al repetir el caso y queda registrado como intermitente. La validación institucional de CP-18 sigue pendiente.
- La suite científica obtuvo 20 aprobadas en HTTP con la fixture ampliada y 20 en HTTPS con la fixture reducida. El ensayo HTTPS de excepción obtuvo dos aprobadas adicionales. Chrome aprobó dos recorridos, incluida importación TXT, guardado y recarga, confirmación, descarga y vista móvil. Angular compiló sin advertencias.
- Los artefactos de esta fase están en `.local/qa-phase5/`. Los informes `ciencia-http-final.log`, `ciencia-tls-final.log`, `chrome-final.log`, `regresion-http.log` y `regresion-tls.log` acompañan los CSV, capturas y resultados por perfil.

El siguiente bloque incorpora análisis inferencial y generación de informes. El equipo debe acordar instrumentos definitivos, significación de Aiken, retención, custodia de claves y permisos de exportación antes de habilitar datos reales. Angular se conservó en la versión 20. [Protocolo](RESEARCH_PROTOCOL.md) · [Reglas](SCORING.md) · [Diccionario](DATA_DICTIONARY.md)

## Fase 4 · 30 de noviembre de 2026

La autorreflexión cierra el ciclo pedagógico de demostración. El estudiante recupera borradores, presenta una ficha válida, consulta el resumen y decide qué trasladar a una nueva meta. La ficha distingue los datos observados y las respuestas declaradas. Tutor Ausubel ofrece preguntas metacognitivas y orientación curricular con citas.

El docente consulta grupos y asignaturas vigentes, revisa la trayectoria seudonimizada, registra observaciones, incide en solicitudes de acompañamiento y documenta asistencia e incidencias. Las reflexiones presentadas se muestran según la elección del estudiante. Los programas preparados son sintéticos, de doce fechas y separados por perfil. La revisión de 10 de 12 asistencias se calcula de forma descriptiva.

Las migraciones `20261130_0005` y `20261130_0006` agregan once tablas, el estado de autorreflexión, el permiso de programa y el prompt versionado. Los cambios preservan sesiones existentes y datos de fases previas. La API 0.4 publica el detalle en `/api/openapi.json`. Las rutas y comandos están en el [README](../README.md#fase-4-y-sustentación).

### Estado de las historias

| Historias | Estado del bloque |
|---|---|
| HU-01, HU-02 | Gestión académica, metas y corpus autorizado conservados. Regresión CP-01 a CP-06. |
| HU-03, HU-04 | Tutor, pistas, monitoreo y recuperación de sesiones conservados. Regresión CP-07 a CP-12. |
| HU-05 | Implementada para demostración. Ficha, resumen, historial y ciclo de nueva planificación verificados por API y Chrome. |
| HU-06 | Panel, observaciones, calendario y asistencia implementados para demostración. El cierre integral de seguridad institucional sigue pendiente. |

La aplicación conserva Angular 20. El siguiente bloque comprende aprobación de instrumentos, cohortes y autorizaciones, piloto, intervención, pretest, postest, SUS, exportaciones y análisis. Antes de usar datos reales se mantienen pendientes el alcance de cifrado y gestión de claves, la revisión pedagógica humana y la actualización del frontend.

### Pruebas y evidencias

| Caso | Resultado en HTTP y HTTPS de prueba |
|---|---|
| CP-13 | Aprobado. Borrador recuperado, aislamiento, pregunta metacognitiva y orientación curricular con página verificable. |
| CP-14 | Aprobado. Rechazo de cierre prematuro y ficha incompleta. La presentación persiste un solo resumen y una secuencia de fases coherente. |
| CP-15 | Aprobado. Filtros, historial propio y creación idempotente tras confirmación. |
| CP-16 | Aprobado. Acceso docente por oferta y matrícula, grupo ajeno rechazado, auditoría y ficha privada resguardada. |
| CP-17 | Aprobado. Observaciones versionadas, incidencias, acompañamiento, calendario consistente y asistencia con evidencia. |
| CP-18 | Aprobado para el alcance técnico local. Autenticación, permisos, origen, separación HTTP/TLS, borradores cifrados y almacenamiento autenticado comprobados. La prueba original de piloto y exportaciones sigue pendiente. |

La suite HTTP reportó 43 pruebas aprobadas, incluidos CP-01 a CP-18, navegación de las fases 2 a 4, reintentos y reinicios deliberados. La suite HTTPS reportó 33 aprobadas y tres omitidas por ser pruebas deliberadas de parada o reinicio en demo. La compilación final de Angular y seis pruebas de Chrome confirmaron el ciclo de fase 4, la presentación en escritorio y móvil, la configuración del programa, la asistencia y los controles de navegación de base. Se conservan los informes anteriores en sus carpetas originales.

La evidencia está en `.local/qa-phase4/`. Los informes `pruebas-http-final.log`, `pruebas-tls-final.log`, `navegacion-final.log` y `angular-build.log` acompañan los JSON separados bajo `http/`, `tls/` y `regresion/`. Chrome capturó la ejecución, la ficha, su versión móvil, el resumen, Mi trayectoria, el panel docente, el detalle individual, el programa y su asistencia. Las capturas están en `screens/04-*.png`. Los ensayos anteriores a la estabilización de respuestas y una carga interrumpida por la actualización de Nginx se conservan como historial de diagnóstico.

Se comprobó que cada perfil devuelve 200 para la ficha propia y 404 para la ficha del otro perfil. Se verificaron Argon2id, la red local, la cookie segura desde HTTPS, el rechazo de contenido cifrado alterado y la auditoría docente. Se restauraron PostgreSQL y los archivos de ambos perfiles en almacenamiento temporal aislado. Las copias cifradas permanecen en `.local/backups/`. El procedimiento de prueba y la cobertura pendiente están en [Seguridad](SECURITY.md).

### Rendimiento y revisión del tutor

El ensayo final usó Qwen3 4B, BGE-M3, Ollama 0.32.15 y el prompt `ausubel-3` en Apple M4 Pro. Las latencias de la tabla se miden desde el cliente hasta entregar la orientación validada. La muestra distribuida usa 15 tandas de dos consultas. Las filas de ráfaga resumen latencia de las orientaciones aceptadas. El JSON conserva además la latencia de cada intento, incluso los rechazos.

| Escenario | Intentos | Rechazos por capacidad | Media | Mediana | p95 |
|---|---:|---:|---:|---:|---:|
| Ambos modelos fríos | 1 | 0 | 3003 ms | 3003 ms | 3003 ms |
| Cargados, una consulta | 1 | 0 | 1225 ms | 1225 ms | 1225 ms |
| Cargados, dos simultáneas | 2 | 0 | 1536 ms | 1536 ms | 2130 ms |
| Cargados, cuatro simultáneas | 4 | 2 | 1732,5 ms | 1732,5 ms | 2304 ms |
| Cargados, ocho simultáneas | 8 | 6 | 1701,5 ms | 1701,5 ms | 2296 ms |
| Cargados, 30 distribuidas | 30 | 0 | 1742,5 ms | 1671 ms | 2465 ms |

Se observaron cero timeouts en la ejecución final. Al incluir rechazos, la media de las cuatro solicitudes fue 1064,5 ms y la de las ocho fue 765,4 ms. La medición fría de 3003 ms y el tamaño de muestra impiden confirmar el criterio de tres segundos en frío. La media del ensayo distribuido describe esta carga sintética.

En las 30 consultas calientes, las medianas por etapa fueron 10 ms para validación de entrada, 52,5 ms de embeddings, 2 ms de Qdrant, 11 ms de verificación documental y 1545,5 ms de generación. El primer token de Ollama tuvo mediana de 631 ms y la velocidad mediana fue 75,8 tokens/s. Preparar modelos ya cargados tomó 57 ms. Ollama informó 100 % GPU, 3,2 GB para generación y 664 MB para embeddings. El menor porcentaje libre reportado por macOS fue 45 %. Los detalles están en `.local/qa-phase4/rendimiento.json`.

Se contrastaron seis orientaciones con el corpus original de Ciencia y Tecnología, Matemática y Comunicación. Ambos modos devolvieron la versión curricular esperada en las tres consultas. La revisión técnica de las seis salidas observó español comprensible y ausencia de repetición literal entre frase y pregunta. Los modos dieron la misma pregunta para Ciencia y Tecnología y Comunicación. En Comunicación la orientación se concentra en identificar la tesis y deja pendiente contrastarla con la evidencia. El texto de apertura repite una fórmula genérica entre temas. La muestra es suficiente para documentar esas limitaciones. La validación pedagógica por docentes y un corpus más amplio siguen pendientes. Los ejemplos completos están en `.local/qa-phase4/rubrica-corpus.json`.

## Fase 3 · 30 de noviembre de 2026

HU-03 y HU-04 quedaron operativas para demostraciones ficticias en HTTP y HTTPS. El estudiante confirma su plan, estudia con fuentes, registra pasos, pausa y recupera el trabajo desde PostgreSQL. La ejecución puede cerrarse en autorreflexión pendiente. HU-05 y la intervención con participantes quedan para fases posteriores.

### Entrega y alcance

- Las revisiones `20261129_0003` y `20261130_0004` añaden diez tablas, tres permisos y dos versiones de instrucciones pedagógicas. La API publica el contrato 0.3.0.
- El Espacio de aprendizaje integra meta, estrategia, submetas, material autorizado, fase, reloj, avisos, tutor y comprobación. El escritorio tiene dos áreas simultáneas y el móvil permite cambiar de área.
- Qwen3 4B genera preguntas en español sobre fragmentos recuperados por BGE-M3. El servidor aplica estrategias, verifica números de referencia y vuelve a comprobar vigencia y alcance antes de mostrar el resultado.
- El docente consulta progreso, tiempos, pistas e incidencias de sus grupos. Investigación y administración usan un historial de laboratorio propio con rúbrica y métricas.

### Evidencia funcional

| Caso | Resultado de demostración |
|---|---|
| CP-07 | Aprobado en HTTP y HTTPS. Orientación generada por Ollama, cita de página 1, descarga validada e idempotencia de consulta comprobada. |
| CP-08 | Aprobado en HTTP y HTTPS. Cuatro niveles distintos, elección explícita de nivel, retroalimentación de un intento y autorreporte persistido. |
| CP-09 | Aprobado en HTTP y HTTPS. Evidencia insuficiente fuera de alcance. Se bloquearon solicitudes de datos, manipulación y señales sintéticas de riesgo. Se descartó un fragmento con instrucciones ajenas. |
| CP-10 | Aprobado en HTTP y HTTPS. Transición a ejecución tras confirmar el plan y cierre en autorreflexión pendiente. Se rechazó el modo experimental en ambos perfiles de prueba. |
| CP-11 | Aprobado en HTTP y HTTPS. Pausa, motivo, tiempos diferenciados y submeta persistidos. Chrome verificó recuperación al recargar. El reinicio deliberado del backend se ejecutó en HTTP. |
| CP-12 | Aprobado en HTTP y HTTPS. Aviso de fase, descarte, solicitud y enfriamiento comprobados. Los límites de inactividad y tiempo de submeta tienen comprobaciones deterministas separadas. |

La fase 3 aprobó ocho pruebas de API y dos de Chrome en HTTP. HTTPS aprobó siete de API y omitió el reinicio deliberado. La regresión aprobó 29 pruebas en HTTP y 20 en HTTPS, incluidos CP-01 a CP-06 en ambos. La prueba de parada de Qdrant, verificada en fase 2, se omitió durante esta regresión. Los resultados originales están en `.local/qa-phase2/`. La fase 3 usa `.local/qa-phase3/` y la regresión, su subdirectorio `regresion/`.

La revisión técnica aplicó la rúbrica a cuatro respuestas sintéticas y contrastó las citas con la página original. Detectó una repetición y un error tipográfico en una pista conceptual. La validación docente con un corpus más diverso sigue pendiente. Los valores introducidos por el script de Chrome verifican persistencia de la rúbrica. [Matriz y rúbrica](TEST_PLAN.md).

### Rendimiento medido del tutor

Qwen3 4B y BGE-M3 reportaron ejecución GPU en el Apple M4 Pro. La prueba usó Ollama 0.32.15 y un contexto de generación de 4096 tokens. La latencia completa se tomó desde el cliente HTTP hasta recibir orientación validada. Se usaron consultas sintéticas sobre el ciclo del agua y la configuración enfocada por defecto.

| Escenario | n | Sin orientación generada | Media | Mediana | p95 |
|---|---:|---:|---:|---:|---:|
| Arranque frío de ambos modelos | 1 | 0 | 3588 ms | 3588 ms | 3588 ms |
| Serie caliente y secuencial | 5 | 0 | 1252,4 ms | 1217 ms | 1458 ms |
| Quince tandas de dos consultas | 30 | 0 | 1773,4 ms | 1760 ms | 2618 ms |
| Exploratoria, prueba adicional | 1 | 1 | — | — | — |

La ejecución exploratoria publicó evidencia insuficiente para una consulta que el modo enfocado sí contestó. Chrome registró otras orientaciones exploratorias con fuente. El banco completo queda guardado con resultados individuales y mediciones de servidor y cliente. La muestra fría superó tres segundos. Las series calientes de este corpus quedaron por debajo en promedio. El resultado queda limitado a ese corpus y a dos consultas en paralelo.

| Etapa, mediana de tanda concurrente | Medición |
|---|---:|
| Validación de entrada | 8 ms |
| Embedding | 46,5 ms |
| Qdrant | 2 ms |
| Verificación documental | 8 ms |
| Construcción de contexto | < 1 ms |
| Primer token dentro de Ollama | 614,5 ms |
| Generación | 1646,5 ms |
| Validación de salida | < 1 ms |
| Generación efectiva | 74,8 tokens/s |

El primer token frío de Ollama tardó 1521 ms y la generación completa fría 2371 ms. La respuesta llega al estudiante después de verificar su estructura y citas. El registro numérico de 0 ms indica redondeo, no ausencia de trabajo.

### Seguridad y operación

- Se comprobó denegación de sesión ajena, permisos de grupo, separación de operadores y cancelación antes de publicar. El estudiante recibe una respuesta depurada. Los roles autorizados ven métricas en el laboratorio.
- Se revisaron los archivos visibles para Git y los logs de API y worker de los dos perfiles. Se buscó exposición de credenciales y de muestras bloqueadas.
- Los perfiles conservan bases, colecciones, archivos, turnos y credenciales separados. Ollama es nativo y solo escucha por loopback. El procedimiento de conservación se probó en modo de conteo.
- El esquema de Qwen se validó antes de publicar. Tras la primera ejecución se versionó el prompt y se separaron la pregunta del mensaje, la descomposición y la verificación. Se volvieron a ejecutar los casos.

### Próximo bloque

Completar HU-05 con ficha de autorreflexión y cierre de sesión. Ampliar HU-06 con seguimiento docente y revisión de incidentes. Antes de habilitar la intervención, ejecutar evaluación docente del tutor, calibrar la seguridad y el umbral con más materiales y confirmar la latencia con un protocolo representativo.

## Fase 2 · 29 de noviembre de 2026

Se completaron el acceso seudonimizado, la gestión académica y el planificador de HU-01. HU-02 llegó hasta la recuperación semántica real de versiones autorizadas en el Laboratorio RAG. Se conservaron los perfiles y las cuentas ficticias de la primera fase.

### Entregado

- Catálogo de niveles, periodos, grados, secciones, asignaturas, cursos, unidades, temas y asignaciones. Gestión de cuentas y padrón limitado al docente asignado.
- Agenda semanal, reprogramación, submetas con progreso, filtros de estado y asignatura, historial y control de edición por revisión.
- Biblioteca versionada en almacenamiento privado. Validación PDF/DOCX, revisión del texto, aprobación, cola persistente, reindexación y retiro.
- Laboratorio administrativo y de investigación con BGE-M3 y fuentes verificadas. OpenAPI 0.2.0, revisión Alembic `20261129_0002` y capturas de Chrome.

### Evidencia de los casos de investigación

| Caso | Resultado en HTTP y HTTPS |
|---|---|
| CP-01 / CF-01 | Aprobado. Inicio seudonimizado, espacio propio y curso matriculado. El docente recibió 404 para una sección ajena. |
| CP-02 / CF-02 | Aprobado. Meta y dos submetas recuperadas después de guardar y filtrar. |
| CP-03 / CF-03 | Aprobado. Reprogramación, orden de submetas e historial persistieron. Se rechazó la revisión obsoleta y la cuenta ajena recibió 404. |
| CP-04 / CF-04 | Aprobado. PDF y DOCX se extrajeron, revisaron e indexaron en Qdrant. Se rechazaron duplicados, firma inválida y contenido con macro. Un PDF sin texto quedó marcado como OCR requerido. |
| CP-05 / CF-05 | Aprobado. La consulta recuperó una cita real de la página 1 y descartó una pregunta ajena al tema. |
| CP-06 / CF-06 | Aprobado. Se excluyeron pendientes, archivados y ámbitos ajenos. La API rechazó en ambos sentidos archivos y contextos del otro perfil. |

Los 12 casos posteriores de la matriz de 18 continúan pendientes. El equipo debe medir el flujo completo del tutor antes de evaluar el objetivo de 3 segundos. [Plan de pruebas](TEST_PLAN.md) · [Protocolo científico](RESEARCH.md).

### Mediciones de la demostración HTTP

| Consulta de CP-05 | Embedding | Recuperación y revalidación | Tiempo total del servicio |
|---|---:|---:|---:|
| BGE-M3 frío | 861 ms | 11 ms | 887 ms |
| BGE-M3 cargado, primera repetición | 41 ms | 5 ms | 59 ms |
| BGE-M3 cargado, segunda repetición | 34 ms | 6 ms | 48 ms |
| BGE-M3 cargado, tercera repetición | 30 ms | 5 ms | 43 ms |

El promedio de las tres repeticiones con el modelo cargado fue de 50 ms. La primera coincidencia obtuvo similitud coseno 0,6433, con umbral 0,47. Cada PDF y DOCX corto produjo un fragmento. El PDF tardó 3 ms en extracción, 83 ms en embedding y 12 ms en indexación y verificación. El DOCX tardó 8, 85 y 12 ms respectivamente. La prueba del algoritmo con bloques largos produjo 14 fragmentos y un máximo de 519 tokens estimados.

### Verificaciones adicionales

- Nueve pruebas de API de fase 2 en HTTP. Incluyeron restablecimiento con revocación, publicación de una segunda versión y recuperación tras detener Qdrant. Se agotaron tres intentos, se reinició Qdrant, se reindexó el documento y se comprobó la persistencia tras reiniciar backend y worker.
- Veintiuna comprobaciones adicionales por HTTP, incluidas 12 de la API de acceso y nueve de Chrome. Cuatro son pruebas de las pantallas de fase 2. Verificaron gestión académica y cuentas, creación y edición de metas, carga y revisión docente y búsqueda en el laboratorio. Las capturas y los JSON de QA quedaron en `.local/qa-phase2/`.
- Veinte pruebas en HTTPS con certificado verificado. La parada deliberada de Qdrant se ejecutó solo en el perfil HTTP de demostración.
- Migración actual y `alembic check` sin divergencias en ambos perfiles. Compilación Angular y validación Nginx completadas.
- Colecciones independientes de 1024 dimensiones con similitud coseno y volúmenes documentales independientes. Se verificó acceso desde contenedores a Ollama, que escucha únicamente en `127.0.0.1:11434`.
- Revisión de contraseñas de demo y base de datos en archivos visibles para Git y logs de ejecución. Las capturas se tomaron después de cerrar los formularios de credenciales.

### Incidencias corregidas

El worker necesitaba registrar los modelos de cuentas para resolver las claves foráneas. La búsqueda final necesitaba indicar explícitamente las uniones SQL. La navegación de Chrome también reveló que varios selectores no tenían un nombre accesible estable. Se corrigieron los tres puntos y se repitieron sus verificaciones.

### Límites y siguiente bloque

- El sistema marca PDF sin texto para OCR. La extracción óptica y las referencias de página en DOCX requieren información adicional.
- Aprobar una nueva versión archiva la anterior. Puede haber un intervalo de evidencia insuficiente hasta que se verifique el índice nuevo.
- El planificador documenta intención, tiempos previstos y progreso de submetas. El tutor socrático, el reloj experimental, la ejecución, la autorreflexión y la evaluación de participantes quedan pendientes.
- Revisar Angular 21 en una rama separada con el mismo Node 24 y TypeScript 5.9. Preparar un conjunto de consultas curriculares para calibrar el umbral y medir la primera orientación validada del tutor. [Decisiones](DECISIONS.md).

## Fase 1 · 29 de noviembre de 2026

El entorno demo y el perfil HTTPS institucional de prueba usan cuentas ficticias, volúmenes independientes y un Ollama local compartido. El repositorio Git se inicializó en `~/ausubel-edu` sin sobrescribir un proyecto anterior.

### Entorno comprobado

| Recurso | Resultado |
|---|---|
| Equipo | macOS 27.2.1, ARM64, Apple M4 Pro con 14 núcleos y 24 GB de memoria unificada. Aproximadamente 227 GiB libres en disco al inspeccionar. |
| Docker | Desktop 4.98.0, motor 29.9.2, Compose 5.6.1 y VM ARM64 con 14 CPU y cerca de 7,75 GiB. El motor se inició desde Docker Desktop. |
| Herramientas | VS Code 1.148.0, Git 2.54.0, Node 24.21.0, npm 11.19.0, Python local 3.12.14 y 3.14.7, uv 0.12.5. |
| Aplicación | Angular 20.3.35 y TypeScript 5.9.3. Python 3.12.16, FastAPI 0.165.0, PostgreSQL 17.12, Qdrant 1.15.5 y Nginx 1.30.8 en Docker. |
| IA | Ollama 0.32.15 nativo, Qwen3 4B y BGE-M3. Los archivos de los modelos ocupan aproximadamente 3,4 GiB. |
| Puertos | Los puertos 5000 y 7000 estaban ocupados. También había procesos en 7437, 49374, 49531–49532, 49580–49581, 49993 y 50485. Se reservó 4280 para HTTP, 4443 para TLS y 11434 para Ollama. |

### Entregado

- Compose con proxy de un solo origen, redes, volúmenes persistentes y comprobaciones de estado. PostgreSQL y Qdrant sin puertos publicados.
- FastAPI y OpenAPI. Migración `20261129_0001` para cuentas, roles, permisos, sesiones, auditoría y límite de intentos.
- Argon2id, cookies de sesión revocables, protección de origen y autorización en el backend. Cuatro cuentas ficticias por perfil.
- Angular con ingreso editorial, recursos SVG originales y cuatro espacios de rol. El panel administrativo consulta el estado de los servicios.
- Identidad provisional editable, documentación de arquitectura y modelo relacional, protocolo científico y backlog con 18 casos funcionales.

### Verificaciones ejecutadas

| Comprobación | Resultado |
|---|---|
| Angular y Docker | Compilación de producción de Angular. Compilación y arranque revisados en los dos perfiles de Compose. |
| PostgreSQL | Revisión `20261129_0001` aplicada. `alembic check` sin divergencias. Cuatro cuentas ficticias con Argon2id en cada base. |
| HTTP | 17 comprobaciones aprobadas. Doce de API y cinco de navegador en Chrome, entre ellas ingreso, cierre de sesión, permisos, teclado y vista móvil. |
| HTTPS | 12 comprobaciones de API aprobadas con el certificado local verificado, incluida la cookie Secure. Nginx validó su configuración. |
| Disponibilidad | Al detener Qdrant en demo, `/ready` devolvió 503 y `/live` devolvió 200. Después de iniciarlo, ambos perfiles devolvieron `ready: true`. |
| Ollama | Embedding real de 1024 dimensiones y generación de texto desde el contenedor. Ollama indicó 100 % GPU en ambos modelos durante la prueba. |

Los 18 casos de la intervención permanecen pendientes. Las verificaciones anteriores corresponden a la fundación técnica.

### Incidencias corregidas

- La terminal tenía configurado otro host de Ollama. Las descargas se ejecutaron con `OLLAMA_HOST=127.0.0.1:11434`.
- El enlace de salto perdía el foco por la resolución del fragmento en Angular. Se corrigió y comprobó con navegación por teclado.
- Una repetición de las pruebas detectó que los ingresos válidos agotaban el límite por código. Se ajustó el conteo y se añadió una prueba de regresión.
- Un reporte de fallo mostró contraseñas ficticias del perfil HTTP. Las cuatro contraseñas se renovaron, las sesiones anteriores expiraron y los reportes protegen esos valores.

### Pendiente

- El ciclo de sesión, las asignaciones, los consentimientos, los materiales curriculares y el índice RAG se incorporan en los siguientes bloques.
- La validación de instrumentos, las métricas científicas, las exportaciones, los filtros pedagógicos para menores, las políticas de retención y las restauraciones de respaldo siguen planificadas.
- Angular 20 queda fuera de LTS según el calendario oficial. Revisar su actualización antes de utilizar datos reales. El certificado TLS local requiere confianza explícita y su vigencia es de 45 días. [Calendario de Angular](https://angular.dev/reference/releases).

### Siguiente bloque

Completar HU-01 con catálogo académico, asignación por grupo y un plan persistido. Continuar HU-02 con carga PDF/DOCX, aprobación por versión y recuperación real de fragmentos autorizados con citas.
