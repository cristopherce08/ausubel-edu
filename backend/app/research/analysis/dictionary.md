# Datos congelados del laboratorio
Todos los archivos corresponden al mismo estudio, perfil y ejecución del manifiesto. Son datos de demostración.
Los CSV usan UTF-8, coma, punto decimal, booleanos 0/1 y valores faltantes vacíos. Las diferencias son O2 menos O1.

| Archivo | Unidad | Campos |
|---|---|---|
| pares.csv | Par completo autorizado | Código seudonimizado, asistencia aprobada, elegibilidad, inclusión, sensibilidad, huella, puntajes pre/post/dif |
| inclusion.csv | Participante registrado | Estado de autorización, completitud por fase, asistencia, elegibilidad, inclusión, decisión, motivos y PAAR inicial cuando procede |
| descriptivos.csv | Variable y fase | n, media, mediana, DE y varianza muestral, extremos, cuartiles lineales, RIC, variación y signos |
| normalidad.csv | Variable | W, p, asimetría, conteo de atípicos y advertencias |
| contrastes.csv | Variable | Método, estadístico, IC, p, Holm, decisión, grados de libertad o rangos, ceros, empates y Z compatible cuando corresponda |
| efectos.csv | Variable | Medida dz o r, valor y magnitud orientativa |
| transiciones.csv | Celda pretest/postest por variable | Conteo y denominador |
| sus.csv | Respuesta SUS asignada y autorizada | Código seudonimizado y valor en la escala 0–100 |
| latencias.csv | Intento de consulta local | Perfil frío/caliente, tipo de carga, estado, tiempo total y procedencia |
| latencias_resumen.csv | Grupo técnico | Total, éxitos, rechazos, error, timeout, disponibilidad y descriptivos válidos |
| casos_tecnicos.csv | Uno de los 18 CP | Historia, estado, referencia de evidencia y versión técnica |

La matriz de pares conserva pares completos fuera del conjunto principal. Filtra incluido=1 para reproducir el análisis principal.
Las filas reservadas protegen códigos sin autorización vigente. Los datos excluidos pueden tener varios motivos.
Consulta el manifiesto para versiones, criterios y tolerancias. Ejecuta reproduce.py con NumPy y SciPy fijados.
La sintaxis analisis.sps se generó sin ejecutar IBM SPSS. El motor Python reproduce el p exacto condicional de Wilcoxon.
