# Validación Final de Ingeniería y Calidad — Ausubel Edu (`1.0.0-rc.1`)

Este informe consolida únicamente las ejecuciones verificadas tras los últimos cambios funcionales y visuales de la Fase 7. Todo lo reportado proviene de salidas registradas en archivos de verificación local (`.local/qa-phase7/`).

---

## 1. Resumen ejecutivo de resultados

| Bloque | Alcance ejecutado | Resultado verificado |
|---|---|---|
| **Migraciones Alembic** | Esquema `20261130_0010` (`tutor_turns.payload`, `has_check`, `tutor_turn_sources.payload`) | `alembic check`: sin cambios pendientes en `demo` ni en `institutional`. |
| **Compilación Angular 21 LTS y auditoría** | Rama `chore/angular-21` integrada a `main`, `npm audit --omit=dev` | `2.994 s`, `0 vulnerabilities`, `main.ts` con `provideBrowserGlobalErrorListeners()`. |
| **Pruebas unitarias criptográficas, claves y retención** | `test_phase7_crypto_unit.py` + `test_phase7_retention_unit.py` | **3 passed in 0.56s** (0 omitidas, 0 fallos). |
| **Pruebas unitarias cola, psicometría y motor estadístico** | `test_tutor_queue.py`, `test_research_scoring.py`, `test_statistical_engine.py` | **34 passed in 1.65s** (0 omitidas, 0 fallos). |
| **Regresión E2E HTTP (`http://localhost:4280`, `demo`)** | `test_foundation`, `test_phase7_security`, `test_phase7_stabilization`, `test_phase2`, `test_phase3`, `test_phase4`, `test_research_workflow`, `test_statistical_lab` con `AUSUBEL_TEST_DOCKER=1` | **45 passed in 98.74s** (0 omitidas, 0 fallos; **18/18 `CP-01..CP-18` aprobados**). |
| **Regresión E2E HTTPS (`https://localhost:4443`, `institutional`)** | Bloques `step7-https-a` + `step7-https-b` (`test_foundation`, `test_phase2..4`, `test_research_workflow`, `test_statistical_lab`) con TLS verificado | **33 passed, 3 skipped (46.77s)** + **5 passed (6.09s)** = **38 passed**, 3 omitidas deliberadamente por requerir reinicio Docker exclusivo de `demo` (`AUSUBEL_TEST_DOCKER`), **18/18 `CP-01..CP-18` aprobados**. |
| **Pruebas de navegador y accesibilidad (Chrome)** | `test_browser`, `test_phase2_browser`, `test_phase3_browser`, `test_phase4_browser`, `test_research_browser`, `test_statistical_browser`, `test_phase7_accessibility` | **16 passed in 116.98s** (`47/47` comprobaciones DOM/desktop/móvil con `overflowPx == 0`, `unlabeledInputs == 0`, `namelessButtons == 0`, `reduced-motion` y foco). |
| **Verificaciones internas de almacenamiento y perfiles** | `check_phase4_storage`, `check_phase5_storage`, `check_study_rules` en `demo` e `institutional`, + `check_research_profiles` | Aprobados en ambos perfiles (`37` y `14` lecturas auditadas; aislamiento cruzado `200`/`404`). |
| **Estabilidad `CP-08` (36 ensayos sintéticos)** | Matemática, Ciencia y Tecnología y Comunicación, niveles 1–4 + `attempt` + `verify` (`cp08-stability.json`) | **36/36 `ready` y `sufficient` en intento inicial** (`retried=0`, `rejected=0`, `errors=0`, media `1410,9 ms`, `p95=1690 ms`). |
| **Rendimiento y concurrencia local (`rendimiento-final.json`)** | Apple M4 Pro, `qwen3:4b` + `bge-m3:latest` en GPU, cola `2 activas / 6 en espera` | `warm_post_preheat_1`: `904 ms` · `c=1`: `937 ms` · `c=2`: `1562 ms` · `distributed_30`: `2154,5 ms` (`30/30`). En frío `cold_1`: `3337 ms`; en ráfagas `c=4`: `3164,8 ms` y `c=8`: `5531,2 ms` (superan 3,0 s al incluir cola); `c=10`: `8` atendidas y `2` rechazadas limpiamente con `429` (`queue_full`). |
| **Protección histórica de conversaciones** | `scripts/protect-historical.py` en `demo` y luego en `institutional` | `demo`: `534` turnos + `292` fuentes cifradas (`826` verificados, idempotente `0` pendientes); `institutional`: `143` turnos + `16` fuentes (`159` verificados, idempotente `0` pendientes). |
| **Copias de seguridad consolidadas y restauración aislada** | `scripts/protected-backup.py` (`postgres.dump` + `documents.tar` + `qdrant/*.snapshot` + `config.json` + `manifest.json`) | `demo` (`20261130-174331-f1a31270.ausubel-aes`): `428` cuentas, `165` docs, `118` puntos Qdrant, `553/553` turnos verificados, `20` corridas estadísticas; `institutional` (`20261130-174353-96c40e10.ausubel-aes`): `70` cuentas, `68` docs, `28` puntos Qdrant, `143/143` turnos, `15` corridas verificadas. |
| **Escenarios demo A–D y semilla `20261130`** | `scripts/demo-scenarios.py` y descarga PDF/ZIP por escenario (`escenarios-abcd.json`) | Semilla `20261130` (`22deedd3... closed`) intacta; Escenarios A (`30/30`), B (`4` elegibles / `8` excluidos por motivo + `409`), C (`8+/3-/3=0` en `t` y `Wilcoxon`), D (`n=3`, varianza `0`, `not_calculable`) con PDF y ZIP válidos. |

---

## 2. Tasa de finalización funcional (`CP-01` a `CP-18`)

- **Casos oficiales planificados:** `18` (`CP-01` a `CP-18`).
- **Aprobados en entorno local (`http://localhost:4280` y `https://localhost:4443`):** `18 / 18` -> **`TCRF local = 100,0 %`**.
- **Casos con historial de intermitencia documentado:** `CP-08` (estable `36/36` tras precalentamiento y ajuste de reintentos/caché en Fase 7, manteniendo documentada la restricción estocástica en frío o ante ambigüedad sin relajar seguridad ni umbral `0.47`, detallado en [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md)).
- **Validación con participantes reales:** `0 / 18` (`institutional_validated = false`; bloqueado hasta aprobación institucional, ética y docente).

---

## 3. Detalle de mediciones de latencia y concurrencia (`rendimiento-final.json`)

| Condición | Solicitudes | Atendidas | Rechazadas | Cola media (ms) | Generación media (ms) | Total cliente media (ms) | Mediana (ms) | p95 (ms) | Máximo (ms) | ¿Cumple `<= 3000 ms`? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| `cold_1` (en frío) | 1 | 1 | 0 | 0,0 | 2369,0 | **3337,0** | 3337,0 | 3337 | 3337 | No (`model_load_ms = 812`) |
| `warm_post_preheat_1` | 1 | 1 | 0 | 0,0 | 841,0 | **904,0** | 904,0 | 904 | 904 | **Sí** |
| `concurrency_1` | 1 | 1 | 0 | 0,0 | 861,0 | **937,0** | 937,0 | 937 | 937 | **Sí** |
| `concurrency_2` | 2 | 2 | 0 | 0,0 | 1438,5 | **1562,0** | 1562,0 | 2115 | 2115 | **Sí** |
| `concurrency_4` (ráfaga) | 4 | 4 | 0 | 905,0 | 2137,5 | **3164,8** | 3117,0 | 5149 | 5149 | No (incluye cola) |
| `concurrency_8` (ráfaga) | 8 | 8 | 0 | 3167,8 | 2210,9 | **5531,2** | 5433,0 | 9931 | 9931 | No (incluye cola) |
| `concurrency_10` (saturación) | 10 | 8 | 2 | 3281,4 | 2319,0 | **5813,2** *(válidas)* / `4683,0` *(todas)* | 5765,0 *(válidas)* | 10224 | 10224 | No (contrapresión esperada `429`) |
| `distributed_30` (15 oleadas × 2) | 30 | 30 | 0 | 0,0 | 2043,5 | **2154,5** | 2083,0 | 3200 | 3208 | **Sí** |

Consumo observado durante todas las pruebas: `qwen3:4b` `3,2 GB` (`100 % GPU`), `bge-m3:latest` `664 MB` (`100 % GPU`), memoria libre del sistema entre `37 %` y `40 %`.
