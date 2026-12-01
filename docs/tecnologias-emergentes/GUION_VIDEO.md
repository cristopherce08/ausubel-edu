# Guion de Video Demostrativo (Duración objetivo: 4:45 — Máximo 5:00)

**Proyecto:** *Ausubel Edu: Diseño e implementación de una plataforma educativa inteligente mediante IA generativa, automatización de procesos y tecnologías DevOps.*  
**Regla de grabación:** Usar únicamente cuentas ficticias (`DEMO-EST`, `DEMO-DOC`, `DEMO-INV`, `DEMO-ADM`) sobre el perfil local `demo` (`http://localhost:4280`) y `n8n` local (`http://127.0.0.1:5678`), con los servicios precalentados.

---

## Escena 1 · Introducción y planteamiento del problema (`0:00 – 0:45`)

- **Plano / Pantalla:** Portada de ingreso de Ausubel Edu (`http://localhost:4280`) y diagrama de arquitectura (`ARQUITECTURA.md`).
- **Narración sugerida:**  
  *"Las plataformas educativas con IA suelen enfrentar tres brechas en entornos escolares: exposición de datos estudiantiles a APIs externas, operación manual repetitiva de infraestructura y ausencia de trazabilidad DevOps reproducible. Presentamos Ausubel Edu, una plataforma local-first diseñada para aprendizaje autorregulado con tutoría socrática privada, ampliada ahora con automatización mediante n8n, pipelines CI/CD en GitHub Actions e ingeniería de prompts versionada."*

---

## Escena 2 · Arquitectura de contenedores e IA generativa + RAG (`0:45 – 2:00`)

- **Plano / Pantalla:** Terminal mostrando `docker compose --profile demo --profile automation ps` y navegador ingresando como `DEMO-EST` al **Tutor Socrático** en una sesión activa (o `DEMO-DOC`/`DEMO-INV` en Laboratorio Pedagógico).
- **Acción en vivo:**
  1. Mostrar que `postgres` y `qdrant` están aislados en red interna sin puertos expuestos al anfitrión, mientras `Ollama` (`qwen3:4b` + `bge-m3:latest`) corre localmente en Apple Silicon.
  2. Enviar una consulta curricular con solicitud de **pista graduada** (nivel 1 $\rightarrow$ nivel 2).
  3. Mostrar la respuesta JSON estructurada renderizada en español con **pregunta orientadora y cita verificable** al material aprobado, más el rechazo controlado si se introduce una pregunta sin evidencia o fuera de alcance.
- **Narración sugerida:**  
  *"Cada consulta pasa primero por un filtro determinista de seguridad e inyección de prompts (`policy.py`), recupera como máximo 3 fragmentos aprobados desde Qdrant y PostgreSQL sobre el umbral 0,47 con embeddings BGE-M3, e invoca al modelo local Qwen3 4B bajo el prompt versionado `ausubel-3` con esquema JSON estricto y verificación de citas."*  
  *(Mención transparente)*: *"Aunque la rúbrica menciona APIs de OpenAI, mantenemos Ollama local para resguardar la privacidad de los datos y dejar su validación formal en manos del docente."*

---

## Escena 3 · Automatización de procesos con n8n (`AUT-01` a `AUT-05`) (`2:00 – 3:20`)

- **Plano / Pantalla:** Interfaz autenticada de `n8n` (`http://127.0.0.1:5678`) mostrando los cinco flujos activos y el lienzo de `AUT-02`, seguida de la pestaña de administrador en Ausubel Edu (`DEMO-ADM` $\rightarrow$ `#automatizaciones`).
- **Acción en vivo:**
  1. Señalar que `n8n` reside en el perfil opcional `automation` sobre la red `web`, sin `docker.sock` y autenticándose con token acotado hacia `/api/automation/*`.
  2. Ejecutar un flujo en `n8n` (ej. `AUT-02` o `AUT-04`) o pulsar **Probar AUT-02** / **Recargar flujos** en el panel administrativo.
  3. Mostrar cómo aparecen en tiempo real los resultados persistidos en PostgreSQL: estado (`Exitoso` / `Con advertencia`), duración en `ms`, última y próxima ejecución programada, alerta `AUT-04` de 12 materiales pendientes de revisión sin exponer datos personales e instantánea Qdrant de `AUT-05`.
- **Narración sugerida:**  
  *"Implementamos cinco flujos exportables en n8n: precalentamiento de Ollama (`AUT-01`), monitoreo de disponibilidad (`AUT-02`), digest estadístico de cohortes sintéticas cerradas (`AUT-03`), alerta de materiales pendientes (`AUT-04`) y coordinación segura de respaldos cifrados (`AUT-05`). Todos manejan errores hacia `/api/automation/incident` y quedan bloqueados (`403`) fuera del perfil `demo`."*

---

## Escena 4 · Pipeline CI/CD, seguridad y resultados verificados (`3:20 – 4:45`)

- **Plano / Pantalla:** Editor/terminal mostrando `.github/workflows/ci.yml`, `.github/workflows/local-ollama-e2e.yml`, salida de `python3 scripts/build-release.py --check-only`, `pytest` unitario y tabla de resultados en `EVIDENCIAS.md` / HTTPS `https://localhost:4443` bloqueando automatizaciones.
- **Narración sugerida:**  
  *"En DevOps implementamos dos flujos en GitHub Actions: un pipeline estándar sin LLM que valida bytecode Python, Ruff, ausencia de secretos rastreados, Angular 21 LTS (`npm audit` con 0 vulnerabilidades), 42 pruebas unitarias, las 11 migraciones Alembic sobre PostgreSQL 17 + Qdrant y construcción Docker; y un flujo específico para runner local Apple Silicon cuando se requiera Ollama y Playwright. Conservamos intacta la etiqueta `v1.0.0-rc.1` y toda la regresión funcional de `CP-01` a `CP-18` junto con las nuevas pruebas de automatización."*
- **Cierre (`4:30 – 4:45`):**  
  *"En conclusión, Ausubel Edu demuestra cómo integrar IA generativa local, orquestación n8n segura y CI/CD reproducible manteniendo bloqueo estricto de datos reales hasta completar la aprobación ética, pedagógica y docente."*
