"""Exporta una ejecución reproducible sin escribir datos en el disco del backend."""
import csv
from io import BytesIO, StringIO
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from app.research.analysis.engine import MAIN, VARIABLES
from app.research.reports import clean_csv


REPRODUCE = '''"""Ejecutar en la carpeta extraída tras instalar requirements.txt."""
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

import numpy
import scipy
from motor import run


def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return isclose(a, b, rel_tol=1e-9, abs_tol=1e-10)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


folder = Path(__file__).resolve().parent
manifest = json.loads((folder / "manifiesto.json").read_text(encoding="utf-8"))
for name, version in (("numpy", numpy.__version__), ("scipy", scipy.__version__)):
    if manifest["libraries"][name] != version:
        raise SystemExit(f"{name}: instala la versión del manifiesto")
dataset = (folder / "conjunto.json").read_bytes()
if sha256(dataset).hexdigest() != manifest["dataset_sha256"]:
    raise SystemExit("La huella del conjunto no coincide")
if sha256((folder / "motor.py").read_bytes()).hexdigest() != manifest["engine_sha256"]:
    raise SystemExit("La huella del motor no coincide")
actual = run(json.loads(dataset), manifest["options"])
expected = json.loads((folder / "resultados.json").read_text(encoding="utf-8"))
if not same(actual, expected):
    raise SystemExit("Los resultados no coinciden dentro de la tolerancia")
print("Ejecución reproducida con las tolerancias del manifiesto.")
for name, value in actual["variables"].items():
    print(name, value["pre"]["n"], value["test"]["p"], value["decision"])
'''


def csv_bytes(headers, rows):
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: clean_csv(value) for key, value in row.items()})
    return buffer.getvalue().encode()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def pair_csv(snapshot):
    fields = ["codigo", "asistencia", "elegible", "incluido", "sensibilidad", "version_huella",
              *[f"{key}_{phase}" for key in VARIABLES for phase in ("pre", "post", "dif")]]
    rows = []
    for item in snapshot["pairs"]:
        row = {"codigo": item["code"], "asistencia": item["attendance"], "elegible": item["eligible"],
               "incluido": item["included"], "sensibilidad": item["complementary"], "version_huella": item["instrument_sha256"]}
        for key in VARIABLES:
            pre, post = item["pre"][key], item["post"][key]
            row.update({f"{key}_pre": pre, f"{key}_post": post, f"{key}_dif": post-pre})
        rows.append(row)
    return csv_bytes(fields, rows)


def selection_csv(snapshot):
    return csv_bytes(["codigo", "autorizado", "pretest_completo", "postest_completo", "par_completo", "asistencia",
                      "elegible", "incluido", "decision_confirmada", "motivo_principal", "motivos", "pre_paar"], [
        {"codigo": r["code"], "autorizado": r["authorized"], "pretest_completo": r["pre_complete"],
         "postest_completo": r["post_complete"], "par_completo": r["complete_pair"], "asistencia": r["attendance"],
         "elegible": r["eligible"], "incluido": r["included"], "decision_confirmada": r["decision"],
         "motivo_principal": r["primary_reason"], "motivos": "|".join(r["reasons"]), "pre_paar": r["pre_paar"]}
        for r in snapshot["selection"]
    ])


def descriptive_csv(result):
    fields = ["variable", "fase", "n", "mean", "median", "sd", "variance", "min", "max", "q1", "q3", "iqr",
              "media_diferencia", "variacion_pct", "positivos", "negativos", "ceros"]
    return csv_bytes(fields, [{"variable": key, "fase": phase, **values[phase],
                              "media_diferencia": values["change"]["absolute"], "variacion_pct": values["change"]["percent"],
                              "positivos": values["signs"]["positive"], "negativos": values["signs"]["negative"],
                              "ceros": values["signs"]["zero"]}
                             for key, values in result["variables"].items() for phase in ("pre", "post", "difference")])


def assumptions_csv(result):
    fields = ["variable", "n", "state", "w", "p", "skew", "quartile_skew", "asymmetric", "outliers", "advertencias"]
    return csv_bytes(fields, [{"variable": key, **item["assumptions"], "advertencias": "|".join(item["assumptions"]["warnings"])}
                             for key, item in result["variables"].items()])


def contrast_csv(result):
    fields = ["hipotesis", "variable", "exploratorio", "method", "p_method", "n", "df", "mean_diff", "sd_diff", "se",
              "n_nonzero", "zeros", "ties", "positive_count", "negative_count", "positive_ranks", "negative_ranks",
              "statistic", "z", "p", "hol_m", "decision", "ci95_low", "ci95_high", "p_z_discrepancy"]
    rows = []
    for key, item in result["variables"].items():
        test = item["test"]
        ci = test.get("ci95") or (None, None)
        rows.append({"hipotesis": item["hypothesis"], "variable": key, "exploratorio": item["exploratory"],
                     "hol_m": item.get("p_holm"), "decision": item["decision"], "ci95_low": ci[0], "ci95_high": ci[1], **test})
    return csv_bytes(fields, rows)


def effects_csv(result):
    return csv_bytes(["variable", "hipotesis", "name", "value", "magnitude", "denominator_n"], [
        {"variable": key, "hipotesis": values["hypothesis"], **values["test"]["effect"]}
        for key, values in result["variables"].items()
    ])


def levels_csv(result):
    return csv_bytes(["variable", "nivel_pre", "nivel_post", "count", "n"], [
        {"variable": key, "nivel_pre": levels["levels"][i], "nivel_post": levels["levels"][j],
         "count": count, "n": levels["n"]}
        for key, item in result["variables"].items() if (levels := item["levels"]) is not None
        for i, row in enumerate(levels["transition"]) for j, count in enumerate(row)
    ])


def syntax(result):
    cols = ["codigo A24", "asistencia F3.0", "elegible F1.0", "incluido F1.0", "sensibilidad F1.0",
            "version_huella A64", *[f"{key}_{stage} F8.0" for key in VARIABLES for stage in ("pre", "post", "dif")]]
    lines = [
        "/* AUSUBEL EDU. DEMOSTRACIÓN. Sintaxis generada sin ejecución en SPSS. */",
        "/* Establecer el directorio de trabajo en la carpeta extraída. */",
        "SET UNICODE=ON.",
        "GET DATA /TYPE=TXT /FILE='pares.csv' /ENCODING='UTF8' /ARRANGEMENT=DELIMITED",
        '  /DELCASE=LINE /DELIMITERS=\',\' /QUALIFIER=\'"\' /FIRSTCASE=2',
        "  /VARIABLES=",
        *["  " + spec for spec in cols], "  .",
        "SELECT IF (incluido=1).", "EXECUTE.",
        "EXAMINE VARIABLES=" + " ".join(f"{key}_dif" for key in MAIN) + " /PLOT NPPLOT /STATISTICS DESCRIPTIVES.",
        "/* SPSS puede emplear una convención distinta para p de Wilcoxon, empates y corrección. */",
        "/* La referencia reproducible exacta del informe es reproduce.py. */",
    ]
    for key in MAIN:
        test = result["variables"][key]["test"]
        if test["p"] is None:
            continue
        if test["method"] == "paired_t":
            lines += [f"T-TEST PAIRS={key}_post WITH {key}_pre (PAIRED) /CRITERIA=CI(.95)."]
        else:
            lines += [f"NPAR TESTS /WILCOXON={key}_post WITH {key}_pre (PAIRED)."]
    return ("\n".join(lines) + "\n").encode()


def build_package(snapshot, dataset_bytes, result, meta, source, report, dictionary):
    tech = snapshot["technical"]
    sus = snapshot["sus"]
    latency = result["technical"]["latencies"]
    files = {
        "manifiesto.json": json_bytes(meta), "conjunto.json": dataset_bytes, "resultados.json": json_bytes(result),
        "pares.csv": pair_csv(snapshot), "inclusion.csv": selection_csv(snapshot),
        "descriptivos.csv": descriptive_csv(result), "normalidad.csv": assumptions_csv(result),
        "contrastes.csv": contrast_csv(result), "efectos.csv": effects_csv(result), "transiciones.csv": levels_csv(result),
        "sus.csv": csv_bytes(["code", "value"], sus),
        "casos_tecnicos.csv": csv_bytes(["codigo", "hu", "estado", "evidencia", "release", "registrado_en"], result["technical"]["cases"]),
        "latencias.csv": csv_bytes(["thermal", "load", "status", "elapsed_ms", "evidence", "recorded_at"], tech["latencies"]),
        "latencias_resumen.csv": csv_bytes(["thermal", "load", "requests", "successful", "rejected", "errors", "timeouts",
                                          "rejection_rate", "availability", "p95", "mean", "median", "sd", "max"],
                                          [{**row, **row["valid_times"]} for row in latency]),
        "informe.pdf": report, "diccionario.md": dictionary.encode(),
        "motor.py": source, "reproduce.py": REPRODUCE.encode(),
        "requirements.txt": "".join(f"{key}=={meta['libraries'][key]}\n" for key in ("numpy", "scipy")).encode(),
        "analisis.sps": syntax(result),
    }
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, value in files.items():
            info = ZipInfo(name)
            info.external_attr = 0o600 << 16
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, value)
    return output.getvalue()
