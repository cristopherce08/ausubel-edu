# Manual de Preparación y Conducción de Sustentación Académica

*Guía paso a paso para demostración segura en perfil demo preservando intacto el entorno institucional*

Este documento guía al expositor durante la demostración en vivo de Ausubel Edu. El modo sustentación opera estrictamente sobre el perfil `demo` (`http://localhost:4280`) y bloquea de raíz cualquier acceso al perfil `institutional`.

## 1. Regla de oro antes de exponer

**Nunca ejecutes pruebas en vivo sobre el perfil institucional (`4443`) ni muestres contraseñas o archivos en `.local/` fuera de la consola del expositor.**

La preparación automática verifica la disponibilidad de Ollama, sube o valida el corpus multiáreas (Ciencia y Tecnología, Matemática, Comunicación), deja lista una meta/sesión de ejemplo y precalienta `qwen3:4b` + `bge-m3:latest`.

## 2. Preparación reproducible previo a la defensa

Ejecuta los siguientes comandos 10 minutos antes de iniciar la exposición:

```sh
make check
make scenarios-demo   # Opcional si deseas mostrar Escenarios A, B, C y D frescos
make sustentacion     # Precalienta modelos, verifica 6 materiales, meta y muestra claves demo
```

> [!IMPORTANT]
> Nota de seguridad: el comando `make sustentacion` imprime las credenciales de demostración únicamente en la terminal local interactiva para el expositor y jamás las escribe en reportes, capturas ni archivos del repositorio.

## 3. Guion sugerido de demostración (10 minutos)

| Minuto | Portal / Vista | Qué mostrar y mensaje clave |
| --- | --- | --- |
| 0:00–1:30 | Acceso + Admin (`DEMO-ADM`) | Separación de perfiles, 4 servicios saludables y panel de precalentamiento + cola 2 activas / 6 en espera. |
| 1:30–4:00 | Docente (`DEMO-DOC`) | Biblioteca curricular (extracción/aprobación PDF-DOCX), seguimiento sin espiar chats y matriz 10/12 de asistencia. |
| 4:00–6:30 | Estudiante (`DEMO-EST`) | Planificador, inicio de sesión en 3 fases, pregunta en Tutor Ausubel con etapas SSE reales, cita `[1]` verificada y pistas socráticas 1–4. |
| 6:30–9:00 | Investigador (`DEMO-INV`) | Centro de Investigación (bloqueo real activo), Laboratorio estadístico con Escenario A (`n=30`) o B (`exclusión`) + descarga de ZIP reproducible. |
| 9:00–10:00 | Terminal / Seguridad | Mostrar estado de claves versionadas AES-256-GCM y resultado de verificación aislada de respaldo (`manifest_verified: true`). |

![Demostración recomendada del flujo estudiante: temporizador, meta y tutor con cita verificable.](assets/manuales/est-sesion.png)
*Demostración recomendada del flujo estudiante: temporizador, meta y tutor con cita verificable.*

## 4. Plan de contingencia durante la presentación

- **Si el primer turno tarda ~3 s:** explica que corresponde a carga inicial si expiraron los 10 minutos de `keep_alive`; tras precalentar vuelve a ~0,9 s.
- **Si se consulta fuera del temario:** aprovecha para mostrar cómo el tutor rechaza alucinar y responde limitación curricular honesta (`insufficient_knowledge`).
- **Si alguien pregunta por investigación real:** aclara que el estudio con participantes reales sigue bloqueado en código hasta contar con aprobación ética, validación pedagógica y autorización institucional.

![Pestaña de Informes PDF y paquete ZIP reproducible listos para mostrar al jurado.](assets/manuales/inv-informes.png)
*Pestaña de Informes PDF y paquete ZIP reproducible listos para mostrar al jurado.*
