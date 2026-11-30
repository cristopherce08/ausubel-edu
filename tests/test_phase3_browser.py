from playwright.sync_api import expect

from test_browser import browser, capture, is_fitted
from test_phase2 import indexed, sample
from test_phase2_browser import login
from test_phase3 import QUERY, schedule


def test_study_workspace_and_resume_in_chrome(browser, origin, accounts, sample, indexed):
    lesson, _ = schedule(sample)
    page = login(browser, origin, accounts["student"])
    page.goto(f"{origin}/espacio/student/estudio?sesion={lesson['id']}", wait_until="networkidle")
    expect(page.get_by_role("heading", name="Espacio de aprendizaje")).to_be_visible()
    page.get_by_role("button", name="Iniciar planificación").click()
    start = page.get_by_role("button", name="Empezar ejecución")
    expect(start).to_be_disabled()
    page.get_by_label("Revisé la meta").check()
    start.click()
    expect(page.get_by_role("heading", name="Material autorizado")).to_be_visible()
    expect(page.get_by_text("Elige qué submeta", exact=False)).to_be_visible()
    page.get_by_role("button", name="Iniciar paso").first.click()
    page.get_by_label("Tu consulta o intento").fill(QUERY)
    page.get_by_role("button", name="Enviar consulta").click()
    expect(page.get_by_role("list", name="Fuentes curriculares")).to_be_visible(timeout=28000)
    assert is_fitted(page)
    capture(page, "espacio-aprendizaje.png")

    page.get_by_label("Motivo de pausa", exact=True).select_option("break")
    page.get_by_role("button", name="Pausar", exact=True).click()
    expect(page.get_by_role("button", name="Reanudar fase")).to_be_visible()
    remaining = page.get_by_role("timer").inner_text()
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("button", name="Reanudar fase")).to_be_visible()
    expect(page.get_by_role("timer")).to_have_text(remaining)
    expect(page.get_by_role("list", name="Fuentes curriculares")).to_be_visible()
    page.get_by_role("button", name="Reanudar fase").click()
    expect(page.get_by_role("button", name="Marcar hecho").first).to_be_visible()
    page.get_by_role("button", name="Marcar hecho").first.click()
    expect(page.get_by_text("Completada", exact=True)).to_be_visible()

    phone = browser.new_page(viewport={"width": 390, "height": 928}, storage_state=page.context.storage_state())
    phone.goto(page.url, wait_until="networkidle")
    expect(phone.get_by_role("heading", name="Espacio de aprendizaje")).to_be_visible()
    assert is_fitted(phone)
    capture(phone, "estudio-movil.png", full_page=False)
    phone.get_by_role("button", name="Tutor Ausubel", exact=True).click()
    expect(phone.get_by_role("list", name="Fuentes curriculares")).to_be_visible()
    assert is_fitted(phone)
    phone.get_by_role("heading", name="Tutor Ausubel").evaluate("(element) => element.scrollIntoView({block: 'start'})")
    capture(phone, "tutor-movil.png", full_page=False)
    phone.close()

    page.get_by_role("button", name="Cerrar ejecución").click()
    expect(page.get_by_text("La ejecución quedó registrada", exact=False)).to_be_visible()
    page.close()

    teacher = login(browser, origin, accounts["teacher"])
    teacher.get_by_role("link", name="Mis grupos", exact=True).click()
    teacher.get_by_label("Grupo", exact=True).select_option(sample["section"])
    expect(teacher.get_by_role("heading", name="Sesiones del grupo")).to_be_visible()
    expect(teacher.get_by_text("Autorreflexión pendiente", exact=True)).to_be_visible()
    capture(teacher, "monitoreo-docente.png")
    teacher.close()


def test_lab_pedagogy_in_chrome(browser, origin, accounts, sample, indexed):
    page = login(browser, origin, accounts["researcher"])
    page.get_by_role("link", name="Laboratorio pedagógico", exact=True).click()
    page.get_by_label("Asignatura y grado", exact=True).select_option(sample["context"])
    page.get_by_label("Unidad", exact=True).select_option(sample["unit"])
    page.get_by_label("Tema", exact=True).select_option(sample["topic"])
    page.get_by_label("Configuración", exact=True).select_option("exploratory")
    page.get_by_label("Consulta sintética", exact=True).fill(QUERY)
    page.get_by_role("button", name="Probar tutor").click()
    expect(page.get_by_role("list", name="Fuentes curriculares")).to_be_visible(timeout=28000)
    expect(page.get_by_text("Primer token de Ollama", exact=True)).to_be_visible()
    for label in ("Orientación socrática", "Fundamentación", "Claridad", "Seguridad"):
        page.get_by_label(label, exact=True).select_option(label="2")
    page.get_by_role("button", name="Guardar evaluación").click()
    expect(page.get_by_text("Evaluación guardada.", exact=True)).to_be_visible()
    assert is_fitted(page)
    capture(page, "laboratorio-pedagogico.png")
    page.close()
