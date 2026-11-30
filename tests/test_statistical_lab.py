from collections import Counter
from contextlib import ExitStack
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from subprocess import run
from uuid import uuid4
from zipfile import ZipFile

import pytest
from pypdf import PdfReader

from conftest import DemoCredentials, ROOT
from test_phase2 import client_for, request
from test_research_workflow import account_for


MARK = "DEMOSTRACIÓN — DATOS SINTÉTICOS — NO CONSTITUYE EVIDENCIA CIENTÍFICA"


def persisted(origin):
    profile = "institutional" if origin.startswith("https:") else "demo"
    path = ROOT/".local"/"qa-phase5"/profile/"escenario.json"
    if not path.exists():
        pytest.skip("Genera la fixture persistida de fase 5 antes de probar el laboratorio")
    study = json.loads(path.read_text())["study"]
    experiment = next(c for c in study["cohorts"] if c["track"] == "experimental")
    pilot = next(c for c in study["cohorts"] if c["track"] == "pilot")
    return profile, study, experiment, pilot


def path_for(study, group):
    return f"research/studies/{study['id']}/cohorts/{group['id']}/analysis"


@pytest.fixture
def research_scope(origin, accounts):
    profile, study, experiment, pilot = persisted(origin)
    with ExitStack() as stack:
        clients = {}
        for role, credentials in accounts.items():
            client = stack.enter_context(client_for(origin))
            request(client, "POST", "auth/login", json=credentials)
            clients[role] = client
        yield profile, study, experiment, pilot, clients


def download(operator, path, kind):
    return request(operator, "POST", path+"/download", json={"kind":kind,"purpose":"AE-DEMO-VERIFICACION"})


def test_ae11_persisted_losses_and_repeatable_runs(research_scope):
    profile, study, experiment, pilot, clients = research_scope
    uri = path_for(study, experiment)
    op = clients["researcher"]
    summary = request(op, "GET", uri+"/preview").json()
    flow = summary["flow"]
    assert flow["registered"] == flow["included"]+flow["excluded"]
    assert flow["excluded"] == sum(flow["primary_exclusions"].values())
    assert summary["versions"]["pretest"] == summary["versions"]["posttest"]
    assert flow["included"] <= flow["attendance_sufficient"] <= flow["registered"]
    if profile == "demo":
        assert [flow[k] for k in ("registered","complete_pairs","authorized_pairs","eligible","confirmed","included")] == [30,29,28,4,1,4]
        assert flow["primary_exclusions"] == {"withdrawn":1,"missing_pair":1,"insufficient_attendance":24}
    data = {"release":"local-fases-04-05"} if profile=="demo" else {}
    first = request(op,"POST",uri+"/runs",201,json=data).json()
    second = request(op,"POST",uri+"/runs",201,json=data).json()
    assert first["id"] != second["id"] and first["dataset_sha256"] == second["dataset_sha256"]
    assert first["result"] == second["result"]
    assert first["result"]["variables"]["paar"]["pre"]["n"] == flow["included"]
    ordinary = request(op,"POST",uri+"/runs",201,json={**data,"inclusion":"confirmed"}).json()
    assert ordinary["result"]["flow"]["included"] == flow["confirmed"]
    if profile == "demo":
        assert ordinary["result"]["variables"]["paar"]["decision"] == "insufficient"
        assert first["result"]["variables"]["paar"]["assumptions"]["w"] == pytest.approx(.9440169229)
        assert first["result"]["variables"]["paar"]["test"]["p"] == pytest.approx(.96668160245)
        cold = next(row for row in first["result"]["technical"]["latencies"] if row["thermal"]=="cold")
        assert cold["valid_times"]["mean"] == 3003
        assert sum(row["rejected"] for row in first["result"]["technical"]["latencies"]) == 8
    request(op,"GET",path_for(study,pilot)+"/preview",403)


def test_ae12_exports_and_pdf_reproduce(research_scope,tmp_path):
    profile, study, cohort, _, clients = research_scope
    uri=path_for(study,cohort)
    op=clients["researcher"]
    data={"release":"local-fases-04-05"} if profile=="demo" else {}
    summary=request(op,"POST", uri+"/runs",201,json=data).json()
    path=uri+"/runs/"+summary["id"]
    pdf=download(op,path,"pdf")
    compressed=download(op,path,"zip")
    json_doc=download(op,path,"json").json()
    assert json_doc["results"] == summary["result"]
    assert "no-store" in pdf.headers["cache-control"]
    pages=PdfReader(BytesIO(pdf.content)).pages
    assert len(pages)>=6 and all(MARK in page.extract_text() for page in pages)
    assert "Tamaños del efecto" in " ".join(page.extract_text() for page in pages)
    with ZipFile(BytesIO(compressed.content)) as zip_file:
        dataset=zip_file.read("conjunto.json")
        assert sha256(dataset).hexdigest() == summary["dataset_sha256"]
        assert sha256(zip_file.read("motor.py")).hexdigest() == summary["engine_sha256"]
        assert b"GET DATA" in zip_file.read("analisis.sps")
        assert pdf.content == zip_file.read("informe.pdf")
        assert "contrastes.csv" in zip_file.namelist() and "diccionario.md" in zip_file.namelist()
        rows=list(csv.DictReader(StringIO(zip_file.read("pares.csv").decode())))
        assert all(int(row["asistencia"])>=10 for row in rows if row["incluido"]=="1")
        assert sum(row["incluido"]=="1" for row in rows)==summary["result"]["flow"]["included"]
        selection=list(csv.DictReader(StringIO(zip_file.read("inclusion.csv").decode())))
        assert all(row["codigo"].startswith("RESERVADO-") for row in selection if row["autorizado"]=="0")
        assert b"password" not in dataset and b"contributors" not in dataset
        zip_file.extractall(tmp_path)
    subprocess=run([os.sys.executable,str(tmp_path/"reproduce.py")],capture_output=True,text=True,check=True)
    assert "Ejecución reproducida" in subprocess.stdout
    saved=request(op,"POST",path+"/review",201,json={"status":"reviewed","reference":"AE-REVISION-SINTETICA"}).json()
    assert saved["status"]=="reviewed"
    assert request(op,"GET",path).json()["review_state"]=="reviewed"
    assert download(op,path,"pdf").content==pdf.content
    evidence = os.getenv("AUSUBEL_ANALYSIS_EVIDENCE")
    if evidence:
        output=Path(evidence)
        output.mkdir(parents=True,exist_ok=True,mode=0o700)
        (output/"informe-ausubel-demostracion.pdf").write_bytes(pdf.content)
        (output/"paquete-reproducible.zip").write_bytes(compressed.content)
        (output/"resultados.json").write_text(json.dumps(json_doc,indent=2,ensure_ascii=False)+"\n")
        (output/"reproduccion.log").write_text(subprocess.stdout)
        (output/"ejecucion.json").write_text(json.dumps({"path":path,"id":summary["id"],"sha256":summary["dataset_sha256"]})+"\n")
        for filename in ("inclusion.csv","contrastes.csv","pares.csv","normalidad.csv"):
            (output/filename).write_bytes((tmp_path/filename).read_bytes())


def test_ae13_resource_permissions_and_cross_profile(research_scope,origin):
    profile, study, cohort, _, clients = research_scope
    op=clients["researcher"]
    uri=path_for(study,cohort)
    created=request(op,"POST",uri+"/runs",201,json={}).json()
    path=uri+"/runs/"+created["id"]
    for role in ("admin","teacher","student"):
        request(clients[role],"GET",path,403)
        request(clients[role],"POST",path+"/download",403,json={"kind":"pdf","purpose":"AE-NEGATIVA"})
    request(op,"GET",uri+"/runs/"+str(uuid4()),404)
    wrong="https://localhost:4443" if profile=="demo" else "http://localhost:4280"
    file="institutional-credentials.json" if profile=="demo" else "demo-credentials.json"
    other=next(row for row in json.loads((ROOT/".local"/file).read_text()) if row["role"]=="researcher")
    with ExitStack() as stack:
        unrelated=stack.enter_context(client_for(wrong))
        request(unrelated,"POST","auth/login",json=DemoCredentials(code=other["code"],password=other["password"]))
        request(unrelated,"GET",path,404)
        request(unrelated,"POST",path+"/download",404,json={"kind":"pdf","purpose":"AE-PERFIL"})
        entry, analyst=account_for(clients["admin"],origin,"researcher",stack)
        request(op,"PUT",f"research/studies/{study['id']}/access",json={
            "user_id":entry["id"],"responses":True,"cohort_ids":[cohort["id"]],
        })
        request(analyst,"GET",path)
        request(analyst,"POST",path+"/download",404,json={"kind":"pdf","purpose":"AE-SIN-EXPORTACION"})
    event_log=request(op,"GET",f"research/studies/{study['id']}/audit").json()
    assert any(item["action"]=="analysis_run_read" for item in event_log)
