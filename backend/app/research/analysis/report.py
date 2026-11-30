"""Informe local a partir de la instantánea y los cálculos congelados."""
from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.research.analysis.engine import MAIN, VARIABLES


WATERMARK = "DEMOSTRACIÓN — DATOS SINTÉTICOS — NO CONSTITUYE EVIDENCIA CIENTÍFICA"
GREEN = colors.HexColor("#153d35")
INK = colors.HexColor("#1d2e27")
PALE = colors.HexColor("#edf0e6")
ACCENT = colors.HexColor("#e3ed9d")
LINE = colors.HexColor("#cdd6c8")
DECISIONS = {
    "insufficient": "Datos insuficientes",
    "not_calculable": "Contraste no calculable",
    "assumptions_review": "Supuestos pendientes de revisión",
    "method_review": "Revisión metodológica pendiente",
    "not_rejected": "No se rechaza H0",
    "favorable": "Se rechaza H0 con cambio favorable",
    "unfavorable": "Se rechaza H0 con cambio desfavorable",
}
METHODS = {"paired_t": "t pareada bilateral", "wilcoxon": "Wilcoxon bilateral"}
NORMAL = {"insufficient": "Insuficiente", "constant": "Diferencias constantes", "rejected": "Evidencia contra normalidad",
          "not_rejected": "Normalidad no rechazada"}
THERMAL = {"cold": "Frío", "warm": "Caliente"}
LOAD = {"sequential": "Secuencial", "concurrent": "Concurrente", "distributed": "Distribuida"}


def fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}".replace(".", ",")


def p_value(value):
    return "—" if value is None else "< 0,001" if 0 < value < .001 else fmt(value)


def string(text):
    return escape(str(text))


def make_pdf(snapshot, result, meta):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=49, rightMargin=49, topMargin=57, bottomMargin=59,
                            title="Ausubel Edu · Informe estadístico de demostración", author="Ausubel Edu")
    styles = {
        "cover": ParagraphStyle("Cover", fontName="Times-Bold", fontSize=36, leading=39, textColor=GREEN, spaceAfter=16),
        "h1": ParagraphStyle("H1", fontName="Times-Bold", fontSize=24, leading=27, textColor=GREEN, spaceAfter=12),
        "h2": ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=GREEN, spaceBefore=12, spaceAfter=6, keepWithNext=True),
        "body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10, leading=15, textColor=INK, spaceAfter=8),
        "small": ParagraphStyle("Small", fontName="Helvetica", fontSize=8.5, leading=12.4, textColor=INK, spaceAfter=7),
        "cell": ParagraphStyle("Cell", fontName="Helvetica", fontSize=8.1, leading=10, textColor=INK, splitLongWords=True),
        "head": ParagraphStyle("Head", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white, splitLongWords=True),
        "tag": ParagraphStyle("Tag", fontName="Helvetica-Bold", fontSize=8, leading=12, textColor=GREEN, alignment=TA_CENTER),
    }
    story = []
    table_index = 0
    measure = result["variables"]
    flow = result["flow"]
    usage = result["usage"]
    technical = result["technical"]

    def paragraph(text, style="body"):
        story.append(Paragraph(string(text), styles[style]))

    def page(title):
        story.append(PageBreak())
        paragraph(title, "h1")

    def table(caption, header, rows, widths=None):
        nonlocal table_index
        table_index += 1
        paragraph(f"Tabla {table_index}. {caption}", "h2")
        matrix = [[Paragraph(string(cell), styles["head"]) for cell in header]]
        matrix += [[Paragraph(string(cell), styles["cell"]) for cell in row] for row in rows]
        result_table = Table(matrix, colWidths=widths or [doc.width/len(header)]*len(header), repeatRows=1, hAlign="LEFT")
        result_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), GREEN),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ("LINEBELOW", (0, 0), (-1, -1), .25, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([result_table, Spacer(1, 10)])

    def chart(values):
        if not values:
            return
        chart = Drawing(doc.width, 120)
        base = 27
        width = (doc.width-50)/len(values)
        ceiling = max(row["count"] for row in values)
        chart.add(Line(25, base, doc.width-25, base, strokeColor=LINE))
        for i, row in enumerate(values):
            x = 25+i*width
            height = 60*row["count"]/ceiling
            chart.add(Rect(x+4, base, max(1, width-8), height, strokeColor=None, fillColor=GREEN))
            chart.add(String(x+width/2, base+height+5, str(row["count"]), fontSize=8, textAnchor="middle"))
            chart.add(String(x+width/2, base-13, fmt(row["low"], 1), fontSize=8, textAnchor="middle"))
        chart.add(String(doc.width/2, 0, "Límite inferior del intervalo (puntos)", fontSize=8, textAnchor="middle"))
        story.append(chart)

    story.append(Spacer(1, 75))
    paragraph("Informe estadístico de demostración", "cover")
    paragraph(snapshot["study"]["title"], "h1")
    paragraph(snapshot["study"]["institution"])
    paragraph(f"{snapshot['cohort']['name']} · Perfil {meta['profile']}")
    story.append(Spacer(1, 36))
    paragraph("O1  →  X  →  O2", "cover")
    paragraph("Diseño preexperimental de un grupo. Comparación intrasujeto de alcance local.")
    paragraph("Resultados calculados con datos sintéticos. Revisión del investigador pendiente al generar el informe.")
    paragraph(f"Ejecución {meta['id']}", "small")
    paragraph(f"Registrada el {meta['created_at']} · Motor {meta['engine_version']}", "small")

    page("Estudio, instrumentos y depuración")
    paragraph("Investigación aplicada de enfoque cuantitativo y método hipotético-deductivo. El protocolo contempla doce sesiones durante seis semanas.")
    table("Versiones congeladas", ["Aplicación", "Versión", "Regla", "Huella SHA-256"],
          [[kind, row["number"], row["rule"], row["sha256"]] for kind, row in snapshot["versions"].items()] or [["Sin datos", "—", "—", "—"]],
          [80, 53, 61, doc.width-194])
    table("Flujo de registros", ["Etapa", "Casos", "Etapa", "Casos"], [
        ["Participantes registrados", flow["registered"], "Pares completos", flow["complete_pairs"]],
        ["Autorizaciones vigentes", flow["authorized"], "Pares completos autorizados", flow["authorized_pairs"]],
        ["Pretest completo", flow["pre_complete"], "Asistencia suficiente", flow["attendance_sufficient"]],
        ["Postest completo", flow["post_complete"], "Elegibles", flow["eligible"]],
        ["Incluidos en el análisis", flow["included"], "Excluidos", flow["excluded"]],
        ["Inclusiones confirmadas", flow["confirmed"], "Asistencia mínima", "10 de 12"],
    ])
    reason_labels = {"withdrawn": "Retiro", "authorization_pending": "Autorización pendiente", "version_mismatch": "Versión incompatible",
                     "missing_pair": "Par incompleto", "insufficient_attendance": "Asistencia insuficiente",
                     "decision_pending": "Decisión pendiente", "methodological_review": "Revisión metodológica"}
    table("Pérdidas muestrales sin duplicación", ["Motivo", "Principal", "Concurrente"],
          [[reason_labels.get(key, key), flow["primary_exclusions"].get(key, 0), flow["overlapping"].get(key, 0)]
           for key in reason_labels])
    paragraph("La columna concurrente admite varios motivos por persona. Los puntajes excluidos se informan solo cuando hay pretest autorizado disponible.", "small")
    comparison = result["loss_comparison"]
    paragraph(f"PAAR pretest de incluidos: n={comparison['included']['n']}, media={fmt(comparison['included']['mean'])}. "
              f"Pretest disponible en excluidos: n={comparison['excluded']['n']}, media={fmt(comparison['excluded']['mean'])}. "
              "Las pérdidas pueden introducir sesgo.", "small")

    page("Descriptivos y cambio observado")
    def summaries(keys):
        return [[measure[key]["label"], measure[key]["pre"]["n"], fmt(measure[key]["pre"]["mean"]),
                 fmt(measure[key]["post"]["mean"]), fmt(measure[key]["difference"]["mean"]),
                 fmt(measure[key]["difference"]["sd"]), fmt(measure[key]["change"]["percent"], 2)]
                for key in keys]
    table("Resultado global y dimensiones", ["Variable", "n", "Media O1", "Media O2", "Media D", "DE D", "Var. %"],
          summaries(MAIN), [doc.width-321, 29, 55, 55, 55, 55, 72])
    table("Indicadores exploratorios", ["Indicador", "n", "Media O1", "Media O2", "Media D", "DE D", "Var. %"],
          summaries(key for key in VARIABLES if key not in MAIN), [doc.width-321, 29, 55, 55, 55, 55, 72])
    paragraph("D = postest − pretest. Var. % = diferencia de medias dividida entre la media del pretest × 100. Se calcula sobre los mismos pares.", "small")
    global_levels = measure["paar"]["levels"]
    if global_levels:
        table("Transición de baremos PAAR", ["O1 / O2", "Bajo", "Medio", "Alto"],
              [[name.title(), *row] for name, row in zip(global_levels["levels"], global_levels["transition"])])
    paragraph("Figura 1. Distribución de las diferencias PAAR", "h2")
    chart(measure["paar"]["plots"]["histogram"])

    page("Supuestos, hipótesis y magnitud")
    table("Shapiro–Wilk sobre D y asimetría", ["Variable", "n", "W", "p", "Asimetría", "Atípicos", "Estado"],
          [[row["label"], a["n"], fmt(a["w"]), p_value(a["p"]), fmt(a["skew"]), a["outliers"], NORMAL[a["state"]]]
           for key in MAIN for row in [measure[key]] for a in [row["assumptions"]]],
          [97, 26, 48, 46, 55, 45, doc.width-317])
    table("Matriz de hipótesis principales", ["Clave / Variable", "Prueba", "Est.", "p bilateral", "p Holm", "Decisión provisional"],
          [[f"{row['hypothesis']} · {row['label']}", METHODS[test["method"]], fmt(test["statistic"]),
            p_value(test["p"]), p_value(row.get("p_holm")), DECISIONS[row["decision"]]]
           for key in MAIN for row in [measure[key]] for test in [row["test"]]],
          [106, 87, 43, 56, 50, doc.width-342])
    table("Tamaños del efecto e intervalos", ["Variable", "Medida", "Efecto", "IC 95 % de D", "Pares sin cero"],
          [[row["label"], test["effect"]["name"], fmt(test["effect"]["value"]),
            " – ".join(fmt(x) for x in test["ci95"]) if test.get("ci95") else "—",
            test.get("n_nonzero", "—")] for key in MAIN for row in [measure[key]] for test in [row["test"]]])
    paragraph("H0 establece ausencia de cambio pareado según la prueba aplicada. La alternativa del contraste es bilateral. El sentido favorable requiere cambio positivo. α = 0,05. Holm se presenta como sensibilidad de cuatro comparaciones.", "small")
    paragraph("Un p de Shapiro superior a 0,05 deja la normalidad sin rechazar. Las observaciones atípicas permanecen en el conjunto. Las decisiones con supuestos pendientes requieren revisión.", "small")
    if result["supplemental"]:
        paragraph(f"Se calculó una sensibilidad descriptiva de {result['supplemental']['n']} pares bajo la excepción registrada. El conjunto principal conserva el mínimo de diez asistencias.", "small")

    page("Evaluación tecnológica y limitaciones")
    notes = []
    for key, title in (("intermittent", "intermitentes"), ("partial", "con pendientes institucionales"), ("failed", "fallidos")):
        codes = [item["codigo"] for item in technical["cases"] if item["estado"] == key]
        if codes:
            notes.append(f"{title}: {', '.join(codes)}")
    detail_note = f" Casos {', '.join(notes)}." if notes else ""
    paragraph(f"Versión técnica {technical['release'] or 'sin registros'}. TCRF local {fmt(technical['tcrf_local'], 1)} %. "
              f"{technical['passed_local']} casos aprobados de {technical['planned']}.{detail_note} La validación institucional está pendiente.")
    table("Latencia completa por condición", ["Modelo / carga", "n", "Éxito", "Rechazos", "Errores", "Timeout", "Media ms", "p95 ms"],
          [[f"{THERMAL.get(row['thermal'], row['thermal'])} / {LOAD.get(row['load'], row['load'])}", row["requests"], row["successful"], row["rejected"], row["errors"],
            row["timeouts"], fmt(row["valid_times"]["mean"], 1), fmt(row["p95"], 1)]
           for row in technical["latencies"]] or [["Sin datos", "—", "—", "—", "—", "—", "—", "—"]],
          [doc.width-372, 32, 42, 55, 44, 51, 74, 74])
    paragraph("La media usa respuestas válidas. La disponibilidad y tasa de rechazo consideran todos los intentos. Meta del protocolo de 3000 ms.", "small")
    table("Usabilidad SUS, escala de 0 a 100", ["Válidos", "Media", "Mediana", "DE", "Mín.", "Máx.", "IC 95 %"],
          [[usage["n"], fmt(usage["mean"]), fmt(usage["median"]), fmt(usage["sd"]), fmt(usage["min"]),
            fmt(usage["max"]), " – ".join(fmt(x) for x in usage["ci95"]) if usage["ci95"] else "—"]])
    paragraph("Criterio de usabilidad SUS > 68. El intervalo t de la media es descriptivo. Los casos sin respuesta permanecen en el recuento de asignados.", "small")
    paragraph("Limitaciones", "h2")
    paragraph("Un solo grupo y ausencia de grupo de control. Historia, maduración, efectos de aplicar el cuestionario y pérdidas de seguimiento pueden explicar parte de la diferencia observada. El alcance es local y la revisión metodológica debe preceder a cualquier informe de investigación real.")
    paragraph("En esta ejecución los datos son sintéticos y las conclusiones se limitan a comprobar el funcionamiento del análisis.")

    page("Reproducibilidad y anexos")
    paragraph(f"SHA-256 del conjunto analítico {meta['dataset_sha256']}", "small")
    paragraph(f"SHA-256 del motor {meta['engine_sha256']}", "small")
    paragraph("Bibliotecas " + ", ".join(f"{key} {value}" for key, value in meta["libraries"].items()), "small")
    paragraph("Opciones " + ", ".join(f"{key}={value}" for key, value in meta["options"].items()), "small")
    table("Anexo de descriptivos de las diferencias", ["Variable", "Var.", "mín.", "Q1", "Mediana", "Q3", "máx.", "RIC"],
          [[row["label"], *[fmt(row["difference"][key]) for key in ("variance", "min", "q1", "median", "q3", "max", "iqr")]]
           for row in measure.values()], [doc.width-336, *[48]*7])
    paragraph("Los anexos descargables incluyen datos por pares, pérdidas, baremos, contrastes, resultados SUS, evidencia técnica, motor Python y sintaxis SPSS. El cálculo usa cuartiles lineales y varianza muestral. Las tablas redondean únicamente para presentación.", "small")
    page("Anexo de descriptivos por fase")
    for phase, caption in (("pre", "Anexo de descriptivos pretest (O1)"), ("post", "Anexo de descriptivos postest (O2)")):
        table(caption, ["Variable", "DE", "Var.", "mín.", "Q1", "Mediana", "Q3", "máx.", "RIC"],
              [[row["label"], *[fmt(row[phase][key]) for key in ("sd", "variance", "min", "q1", "median", "q3", "max", "iqr")]]
               for row in measure.values()], [doc.width-347, 43, 44, 42, 42, 50, 42, 42, 42])

    def chrome(canvas: Canvas, current):
        w, h = A4
        canvas.setFillColor(GREEN)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(49, h-35, "AUSUBEL EDU | LABORATORIO ESTADÍSTICO")
        canvas.setStrokeColor(LINE)
        canvas.line(49, h-42, w-49, h-42)
        canvas.setFillColor(ACCENT)
        canvas.rect(49, 30, w-98, 18, fill=1, stroke=0)
        canvas.setFillColor(GREEN)
        canvas.setFont("Helvetica-Bold", 7.5)
        canvas.drawCentredString(w/2, 36, WATERMARK)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(w-49, 17, f"Página {current.page}")

    doc.build(story, onFirstPage=chrome, onLaterPages=chrome, canvasmaker=lambda *a, **kw: Canvas(*a, **{**kw, "invariant": 1}))
    return output.getvalue()
