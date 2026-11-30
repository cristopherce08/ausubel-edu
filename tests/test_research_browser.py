from contextlib import ExitStack
from pathlib import Path

from playwright.sync_api import expect

from research_fixtures import INSTRUCTIONS, PAAR_ITEMS, VERSION_NOTE
from test_browser import browser, capture, is_fitted
from test_phase2 import indexed, request, sample
from test_phase2_browser import login
from test_research_workflow import account_for, science


def test_ci14_research_navigation_and_real_download(browser, origin, accounts, science):
    page = login(browser, origin, accounts["researcher"])
    page.get_by_role("link", name="Centro de Investigación", exact=True).click()
    expect(page.get_by_role("heading", name="Centro de Investigación", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Estudio", exact=True).select_option(value=science["study"]["id"])
    expect(page.get_by_role("heading", name="Secuencia del protocolo")).to_be_visible()
    capture(page, "05-protocolo.png")
    page.get_by_role("button", name="Instrumentos", exact=True).click()
    page.get_by_label("Versión", exact=True).select_option(value=science["version"]["id"])
    expect(page.get_by_text("Huella de versión", exact=True)).to_be_visible()
    capture(page, "05-versiones.png", full_page=False)
    page.get_by_role("button", name="Juicio de expertos", exact=True).click()
    page.get_by_label("Versión a evaluar").select_option(value=science["version"]["id"])
    expect(page.get_by_role("heading", name="V de Aiken por reactivo")).to_be_visible()
    expect(page.get_by_text("FIC-EXP-5 · Evaluación registrada")).to_be_visible()
    capture(page, "05-juicio-expertos.png", full_page=False)
    page.get_by_role("button", name="Piloto y matriz", exact=True).click()
    page.get_by_role("combobox", name="Cohorte", exact=True).select_option(value=science["pilot"]["id"])
    expect(page.get_by_role("heading", name="Confiabilidad del piloto")).to_be_visible()
    expect(page.get_by_text("Alfa global", exact=True)).to_be_visible()
    capture(page, "05-piloto.png")
    page.get_by_role("combobox", name="Cohorte", exact=True).select_option(value=science["experimental"]["id"])
    expect(page.get_by_role("heading", name="Matriz de pares y asistencia")).to_be_visible()
    expect(page.get_by_role("cell", name="Asistencia insuficiente", exact=False)).to_be_visible()
    assert is_fitted(page)
    capture(page, "05-matriz.png", full_page=False)
    page.get_by_role("button", name="Aplicaciones", exact=True).click()
    page.get_by_role("button", name="Ver estado de Usabilidad SUS").click()
    expect(page.get_by_text("SUS medio (0–100)", exact=True)).to_be_visible()
    capture(page, "05-sus.png", full_page=False)
    page.get_by_role("button", name="Exportaciones", exact=True).click()
    page.locator('select[name="dataset"]').select_option(value="pairs")
    page.get_by_label("Referencia de finalidad").fill("ENSAYO-BROWSER-CSV")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Descargar CSV").click()
    assert downloaded.value.suggested_filename.endswith("-pairs.csv")
    contents = Path(downloaded.value.path()).read_text()
    assert "paar_pre" in contents and "DEMOSTRACIÓN" in contents
    page.get_by_role("button", name="Auditoría", exact=True).click()
    expect(page.get_by_text("Conjunto exportado", exact=True).first).to_be_visible()
    page.close()


def test_ci15_student_draft_reload_confirmation_and_mobile(browser, origin, accounts, sample):
    op = sample["researcher"]
    admin = sample["admin"]
    study = request(op, "POST", "research/studies", 201, json={
        "title": f"Aplicación de demostración {sample['mark']}", "description": "Prueba de navegación.",
    }).json()
    root = f"research/studies/{study['id']}"
    group = request(op, "POST", root + "/cohorts", 201, json={
        "name": "Ensayo de interfaz", "kind": "demo", "track": "experimental", "section_id": sample["section"],
    }).json()
    proof = {"status": "verified", "reference": "CI-15-FIC-001"}
    request(op, "POST", root + "/authorization", 201, json=proof)
    group_path = root + f"/cohorts/{group['id']}"
    with ExitStack() as stack:
        from secrets import token_urlsafe
        password = token_urlsafe(24)
        account, _ = account_for(admin, origin, "student", stack, password)
        request(admin, "POST", "academic/catalog/enrollments", 201, json={
            "student_id": account["id"], "section_id": sample["section"],
        })
        person = request(op, "POST", group_path + "/participants", 201, json={"user_id": account["id"]}).json()
        person_path = group_path + "/participants/" + person["id"]
        for label in ("representative", "assent"):
            request(op, "POST", person_path + "/authorizations/" + label, 201, json=proof)
        request(op, "POST", person_path + "/state", json={"state": "active", "reason": "verified"})
        instrument = request(op, "POST", root + "/instruments", 201, json={"kind": "paar", "name": "PAAR sintético"}).json()
        researcher = login(browser, origin, accounts["researcher"])
        researcher.get_by_role("link", name="Centro de Investigación", exact=True).click()
        researcher.get_by_role("combobox", name="Estudio", exact=True).select_option(value=study["id"])
        researcher.get_by_role("button", name="Instrumentos", exact=True).click()
        researcher.get_by_label("Instrumento", exact=True).select_option(value=instrument["id"])
        researcher.get_by_label("Instrucciones", exact=True).fill(VERSION_NOTE)
        researcher.get_by_label("Importar reactivos TXT").set_input_files({
            "name": "texto-ficticio.txt", "mimeType": "text/plain", "buffer": "\n".join(PAAR_ITEMS).encode(),
        })
        expect(researcher.get_by_label("Reactivos, uno por línea")).to_have_value("\n".join(PAAR_ITEMS))
        researcher.get_by_role("button", name="Guardar como nueva versión").click()
        expect(researcher.get_by_text("Nueva versión guardada.")).to_be_visible()
        result = request(op, "GET", root).json()
        version = next(item["versions"][0] for item in result["instruments"] if item["id"] == instrument["id"])
        assert version["definition"]["items"] == PAAR_ITEMS
        researcher.close()
        request(op, "POST", root + f"/versions/{version['id']}/state", json={"state": "review", "reference": "FIC-REVISADO"})
        app = request(op, "POST", group_path + "/applications", 201, json={
            "version_id": version["id"], "kind": "demo", "instructions": INSTRUCTIONS, "participant_ids": [person["id"]],
        }).json()
        request(op, "POST", group_path + f"/applications/{app['id']}/state", json={"state": "open", "reference": "FIC-APERTURA"})
        student = login(browser, origin, {"code": account["code"], "password": password})
        student.get_by_role("link", name="Cuestionarios", exact=True).click()
        student.get_by_role("button", name="Consultar Cuestionario de demostración").click()
        expect(student.get_by_text("0 de 24 respondidas")).to_be_visible()
        expect(student.locator('input[type=radio]:checked')).to_have_count(0)
        student.get_by_role("group", name="1. " + PAAR_ITEMS[0]).get_by_role("radio", name="A veces").check()
        student.get_by_role("button", name="Guardar avance").click()
        expect(student.get_by_text("Avance guardado.")).to_be_visible()
        student.reload(wait_until="networkidle")
        student.get_by_role("button", name="Consultar Cuestionario de demostración").click()
        expect(student.get_by_text("1 de 24 respondidas")).to_be_visible()
        capture(student, "05-cuestionario.png", full_page=False)
        mobile = browser.new_page(viewport={"width":390, "height":850}, storage_state=student.context.storage_state())
        mobile.goto(origin + "/espacio/student/cuestionarios", wait_until="networkidle")
        mobile.get_by_role("button", name="Consultar Cuestionario de demostración").click()
        assert is_fitted(mobile)
        mobile.get_by_role("heading", name="Preguntas 1 a 6").evaluate("(heading) => heading.scrollIntoView({block:'start'})")
        capture(mobile, "05-cuestionario-movil.png", full_page=False)
        mobile.close()
        for page in range(4):
            expect(student.get_by_role("heading", name=f"Preguntas {page*6+1} a {(page+1)*6}")).to_be_visible()
            for offset in range(6):
                index = page*6 + offset
                student.get_by_role("group", name=f"{index+1}. {PAAR_ITEMS[index]}", exact=True).get_by_role("radio", name="A veces", exact=True).check()
                expect(student.get_by_text(f"{index+1} de 24 respondidas", exact=True)).to_be_visible()
            if page < 3:
                student.get_by_role("button", name="Siguiente", exact=True).click()
        expect(student.get_by_text("24 de 24 respondidas")).to_be_visible()
        expect(student.get_by_role("button", name="Enviar cuestionario")).to_be_disabled()
        student.get_by_label("Confirmo el envío").check()
        student.get_by_role("button", name="Enviar cuestionario").click()
        expect(student.get_by_text("Respuestas enviadas.")).to_be_visible()
        expect(student.get_by_text("Se guardaron tus 24 respuestas", exact=False)).to_be_visible()
        assert "Puntaje" not in student.locator("main").inner_text()
        student.close()
