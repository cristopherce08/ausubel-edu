from datetime import datetime, timedelta
import re

import pytest

from playwright.sync_api import expect

from test_browser import browser, capture, is_fitted
from test_phase2 import indexed, request, sample
from test_phase2_browser import login
from test_phase3 import QUERY, action, schedule
from test_phase4 import ANSWERS


@pytest.fixture
def browser_lesson(sample):
    lesson, _ = schedule(sample)
    yield lesson
    current = request(sample["student"], "GET", f"study/sessions/{lesson['id']}").json()
    if current["phase"] in {"planning", "execution"}:
        action(sample, lesson["id"], "cancel")


def test_complete_synthetic_learning_cycle_in_browser(browser, origin, accounts, sample, indexed, browser_lesson):
    lesson = browser_lesson
    student = login(browser, origin, accounts["student"])
    student.goto(f"{origin}/espacio/student/estudio?sesion={lesson['id']}", wait_until="networkidle")
    student.get_by_role("button", name="Iniciar planificación").click()
    student.get_by_label("Revisé la meta").check()
    student.get_by_role("button", name="Empezar ejecución").click()
    expect(student.get_by_role("button", name="Cerrar ejecución")).to_be_visible()
    material = student.get_by_role("link", name=re.compile("DEMOSTRACIÓN.*Ciclo del agua"))
    with student.expect_download() as download:
        material.click()
    assert download.value.suggested_filename.endswith(".pdf")
    student.get_by_label("Tu consulta o intento").fill(QUERY)
    student.get_by_role("button", name="Enviar consulta").click()
    expect(student.get_by_role("list", name="Fuentes curriculares")).to_be_visible(timeout=30000)
    with student.expect_download() as cited:
        student.get_by_role("list", name="Fuentes curriculares").get_by_role("link").first.click()
    assert cited.value.suggested_filename.endswith(".pdf")
    student.get_by_role("button", name="Pedir pista").click()
    expect(student.get_by_role("list", name="Fuentes curriculares")).to_have_count(2, timeout=30000)
    expect(student.get_by_text("Pista 1", exact=False)).to_be_visible()
    student.get_by_role("button", name="Marcar hecho").first.click()
    expect(student.get_by_text("Completada", exact=True)).to_be_visible()
    capture(student, "04-ciclo-ejecucion.png")
    student.get_by_role("button", name="Cerrar ejecución").click()
    student.get_by_role("link", name="Abrir autorreflexión").click()
    expect(student.get_by_role("heading", name="Autorreflexión", exact=True)).to_be_visible()
    student.get_by_label("¿Qué aprendiste en esta sesión?").fill(ANSWERS["learned"])
    student.get_by_role("button", name="Guardar borrador").click()
    expect(student.get_by_text("Borrador guardado.")).to_be_visible()
    student.reload(wait_until="networkidle")
    expect(student.get_by_label("¿Qué aprendiste en esta sesión?")).to_have_value(ANSWERS["learned"])
    student.get_by_role("button", name="Pedir una pregunta").click()
    expect(student.get_by_text("¿Qué hiciste justo antes", exact=False)).to_be_visible()
    capture(student, "04-autorreflexion.png")
    mobile = browser.new_page(viewport={"width": 390, "height": 900}, storage_state=student.context.storage_state(),
                              ignore_https_errors=origin.startswith("https:"))
    mobile.goto(student.url, wait_until="networkidle")
    expect(mobile.get_by_role("heading", name="Autorreflexión", exact=True)).to_be_visible()
    assert is_fitted(mobile)
    capture(mobile, "04-autorreflexion-movil.png", full_page=False)
    mobile.close()
    for label, value in (
        ("Cumplimiento de mi meta", "4 · Alta"), ("Comprensión del tema", "4 · Alta"),
        ("Utilidad de mi estrategia", "5 · Muy alta"),
    ):
        student.get_by_label(label, exact=True).select_option(label=value)
    for label, field in (
        ("¿Qué dificultad encontraste?", "difficulty"), ("¿Qué estrategia pusiste en práctica?", "used_strategy"),
        ("¿Qué parte de tu estrategia te ayudó?", "helpful"), ("¿Qué cambiarías en la próxima sesión?", "change"),
        ("¿Qué necesitas seguir practicando?", "practice"), ("¿Cuál es tu próximo objetivo?", "next_goal"),
    ):
        student.get_by_label(label).fill(ANSWERS[field])
    student.get_by_label("Solicitar acompañamiento docente").check()
    student.get_by_label("Compartir mi ficha presentada").check()
    student.get_by_role("button", name="Presentar reflexión y cerrar sesión").click()
    expect(student.get_by_role("heading", name="Resumen de sesión")).to_be_visible()
    capture(student, "04-resumen.png")
    student.get_by_role("link", name="Consultar trayectoria y planificar").click()
    expect(student.get_by_role("heading", name="Mi trayectoria")).to_be_visible()
    student.get_by_role("button", name="Preparar una nueva meta").click()
    expect(student.get_by_role("button", name="Crear meta", exact=True)).to_be_disabled()
    student.get_by_label("Confirmo que quiero crear esta meta").check()
    student.get_by_role("button", name="Crear meta", exact=True).click()
    expect(student.get_by_text("Meta creada", exact=False)).to_be_visible()
    capture(student, "04-trayectoria.png")

    teacher = login(browser, origin, accounts["teacher"])
    teacher.goto(f"{origin}/espacio/teacher/seguimiento", wait_until="networkidle")
    expect(teacher.get_by_role("heading", name="Seguimiento académico")).to_be_visible()
    teacher.get_by_label("Grupo", exact=True).select_option(value=sample["section"])
    expect(teacher.get_by_role("button", name=sample["student_code"], exact=True)).to_be_visible()
    capture(teacher, "04-panel-docente.png")
    teacher.get_by_role("button", name=sample["student_code"], exact=True).click()
    expect(teacher.get_by_role("heading", name=f"Trayectoria de {sample['student_code']}")).to_be_visible()
    teacher.get_by_text("Autorreflexión compartida por el estudiante").click()
    expect(teacher.get_by_text(ANSWERS["learned"], exact=True)).to_be_visible()
    teacher.get_by_role("button", name="Registrar observación o incidencia").click()
    teacher.get_by_label("Retroalimentación").fill("Explicar la condensación con un ejemplo de la vida diaria.")
    teacher.get_by_role("button", name="Guardar observación").click()
    expect(teacher.get_by_text("Observación pedagógica guardada.")).to_be_visible()
    assert is_fitted(teacher)
    capture(teacher, "04-seguimiento-individual.png")

    researcher = login(browser, origin, accounts["researcher"])
    researcher.goto(f"{origin}/espacio/researcher/programa", wait_until="networkidle")
    expect(researcher.get_by_role("heading", name="Programa de intervención")).to_be_visible()
    researcher.get_by_label("Nombre del programa ficticio").fill(f"Ensayo ficticio {sample['mark']}")
    researcher.locator("select[name=group]").select_option(value=sample["section"])
    researcher.get_by_role("button", name="Crear programa").click()
    expect(researcher.get_by_text("Primera fecha ficticia")).to_be_visible()
    now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
    monday = now + timedelta(days=7 - now.weekday())
    researcher.get_by_label("Primera fecha ficticia").fill(monday.strftime("%Y-%m-%dT%H:%M"))
    researcher.get_by_role("button", name="Proponer doce fechas").click()
    researcher.locator("#course1").select_option(value=sample["offering"])
    researcher.locator("#unit1").select_option(value=sample["unit"])
    researcher.locator("#topic1").select_option(value=sample["topic"])
    researcher.locator("#teacher1").select_option(index=1)
    researcher.locator("#material1").select_option(value=indexed[0]["version_id"])
    researcher.get_by_role("button", name="Usar este contexto en las doce sesiones").click()
    researcher.get_by_role("button", name="Guardar calendario").click()
    researcher.get_by_role("button", name="Preparar programa ficticio").click()
    expect(researcher.get_by_role("button", name="Marcar realizada")).to_have_count(12)
    capture(researcher, "04-programa.png")
    researcher.get_by_role("button", name="Marcar realizada").first.click()
    expect(researcher.get_by_role("button", name="Marcar realizada")).to_have_count(11)

    teacher.get_by_role("button", name="Calendario y asistencia").click()
    calendar = teacher.locator(".calendar-list")
    expect(calendar.get_by_role("listitem")).to_have_count(12)
    calendar.get_by_role("button").last.click()
    expect(teacher.get_by_role("heading", name="Asistencia de la sesión 1")).to_be_visible()
    teacher.get_by_role("button", name=sample["student_code"], exact=True).click()
    teacher.locator("select[name=state]").select_option(value="present")
    teacher.locator("select[name=evidence]").select_option(value=lesson["id"])
    teacher.get_by_label("Justificación de la revisión").fill("Presencia revisada con evidencia del ciclo de demostración.")
    teacher.get_by_role("button", name="Guardar revisión").click()
    expect(teacher.get_by_text("Revisión de asistencia registrada.")).to_be_visible()
    expect(teacher.get_by_role("cell", name="Presente", exact=True)).to_be_visible()
    capture(teacher, "04-calendario-asistencia.png")
