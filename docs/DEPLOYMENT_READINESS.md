# Evaluación de Preparación para Despliegue e Intervención (`1.0.0-rc.1`)

> [!CAUTION]
> **La preparación técnica del software NO autoriza el inicio de investigación con participantes reales.** En esta versión candidata (`1.0.0-rc.1`), el backend bloquea explícitamente cohortes no sintéticas y exportaciones fuera de demostración hasta que la institución complete las condiciones éticas, pedagógicas y operativas aquí detalladas.

---

## 1. Matriz de estado por dimensión

| Dimensión | Estado actual | Evidencia verificable | Condición pendiente antes de piloto/estudio real |
|---|---|---|---|
| **Ingeniería e infraestructura local** | **Listo (Técnico)** | Docker Compose aislado HTTP/HTTPS, Nginx CSP/TLS, PostgreSQL 17, Qdrant v1.15.5, Ollama nativo `qwen3:4b` + `bge-m3`, migración Angular 21 LTS sin vulnerabilidades `npm`. | Ninguna en capa base; verificar `make check` en el equipo destino final antes de la jornada. |
| **Tutor Virtual y concurrencia** | **Listo con acotación documentada** | Precalentamiento `/api/health/preheat`, cola FIFO `2 activas / 6 en espera`, eventos SSE reales, `CP-08` estable `36/36` en caliente, `distributed_30` media `2,15 s`. | En ráfagas simultáneas (`>= 4` alumnos en el mismo segundo), informar latencia de cola (`3,16–5,53 s`) o escalonar inicios. |
| **Seguridad, cifrado y claves** | **Listo (Técnico)** | Argon2id + sesiones SHA-256 + `HttpOnly; SameSite=Strict`; AES-256-GCM en todas las narrativas incluidas conversaciones históricas (`20261130_0010`); anillo de claves versionado `v2`; puertos BD/Qdrant cerrados. | Verificar FileVault activo en equipo anfitrión y definir custodio institucional de `*-backup.key`. |
| **Retención y respaldos** | **Listo (Herramienta)** | `scripts/retention.py` con vista previa obligatoria y validación de dependencias; `scripts/protected-backup.py` con PostgreSQL + Qdrant + `/app/storage` + restauración aislada verificada. | Aprobar plazos institucionales de retención de acuerdo con normativa escolar y comité de ética. |
| **Validación pedagógica** | **Pendiente de ejecución docente** | Protocolo y rúbrica imprimible de 11 criterios publicados en [`PEDAGOGICAL_VALIDATION.md`](PEDAGOGICAL_VALIDATION.md). | Aplicación de la rúbrica por docentes reales sobre las 3 áreas (Matemática, Ciencia y Comunicación) con cumplimiento 100 % en criterios críticos (C2, C8, C9, C10). |
| **Aprobación institucional y ética** | **Bloqueado por diseño** | Registro de consentimiento/asentimiento y autorización institucional exigidos por backend (`kind == 'demo'`, `synthetic == True`). | Emisión de autorización escrita de la dirección escolar, dictamen ético y recolección de consentimientos informados de apoderados y asentimientos. |
| **Validación psicométrica real** | **Simulada en demostración** | V de Aiken, Alfa de Cronbach y Laboratorio Estadístico verificados en semilla `20261130` y escenarios sintéticos `A`–`D` (`reproduce.py`). | Validación de jueces expertos reales, piloto presencial con datos no sintéticos y revisión del instrumento `PAAR` definitivo. |

---

## 2. Regla estricta de habilitación progresiva

1. **Permitido hoy (`1.0.0-rc.1`):** sustentación académica, demostraciones en entorno local (`profile=demo`), auditoría técnica, pruebas reproducibles con Escenarios `A`–`D` y capacitación docente previa sin datos personales reales.
2. **Bloqueado hoy por software y gobernanza:** carga de identidades nominales, enrolamiento de menores reales sin consentimiento documentado, apertura de cohortes reales (`pilot` / `experimental` no demo) o publicación de resultados sintéticos como evidencia empírica escolar.
