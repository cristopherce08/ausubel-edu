from datetime import UTC, datetime, timedelta, timezone
import secrets

from playwright.sync_api import Error as PlaywrightError, expect
import pytest

from synthetic_documents import WATER, docx
from test_browser import browser, capture, is_fitted
from test_phase2 import indexed, sample


def login(browser, origin, account):
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.set_default_timeout(8000)
    page.goto(origin, wait_until="networkidle")
    page.get_by_label("Código de acceso").fill(account["code"])
    fill_secret(page.get_by_label("Contraseña", exact=True), account["password"])
    page.get_by_role("button", name="Ingresar", exact=True).click()
    expect(page.get_by_role("navigation", name="Navegación del espacio")).to_be_visible()
    return page


def fill_secret(locator, secret):
    try:
        locator.fill(secret)
    except PlaywrightError:
        pytest.fail("El campo de credencial ficticia no está disponible", pytrace=False)


def test_admin_catalog_groups_and_accounts(browser, origin, accounts, sample):
    page = login(browser, origin, accounts["admin"])
    page.get_by_role("link", name="Gestión académica", exact=True).click()
    expect(page.get_by_role("heading", name="Gestión académica")).to_be_visible()
    page.get_by_role("button", name="Grados", exact=True).click()
    expect(page.get_by_text("Cuarto", exact=True)).to_be_visible()
    capture(page, "gestion-academica.png")
    page.get_by_role("link", name="Grupos", exact=True).click()
    expect(page.get_by_text(f"Sección A {sample['mark']}", exact=True)).to_be_visible()
    capture(page, "administracion-grupos.png")
    page.get_by_role("link", name="Cuentas", exact=True).click()
    page.get_by_role("button", name="Nueva cuenta").click()
    page.get_by_label("Rol", exact=True).select_option("researcher")
    fill_secret(page.get_by_label("Contraseña inicial"), secrets.token_urlsafe(22))
    page.get_by_role("button", name="Guardar cuenta").click()
    expect(page.get_by_role("status").filter(has_text="guardada")).to_be_visible()
    assert is_fitted(page)
    capture(page, "cuentas-ficticias.png")
    page.close()


def test_student_week_edit_and_activity(browser, origin, accounts, sample):
    page = login(browser, origin, accounts["student"])
    expect(page.get_by_text(f"Hola, {accounts['student']['code']}")).to_be_visible()
    page.get_by_role("link", name="Planificador", exact=True).click()
    expect(page.get_by_role("heading", name="Planificador semanal")).to_be_visible()
    page.get_by_role("button", name="Nueva meta", exact=True).click()
    form = page.locator(".goal-editor")
    title = f"Practicar el ciclo del agua {sample['mark']}"
    form.get_by_label("Título de la meta").fill(title)
    form.get_by_label("Descripción").fill("Visualizar el ciclo completo.")
    course = form.get_by_label("Asignatura", exact=True)
    course.select_option(sample["offering"])
    form.get_by_label("Unidad", exact=True).select_option(label="Agua y ecosistemas")
    form.get_by_label("Tema", exact=True).select_option(label="El ciclo del agua")
    when = (datetime.now(UTC).astimezone(timezone(timedelta(hours=-5))) + timedelta(days=1)).replace(
        hour=16, minute=30, second=0, microsecond=0,
    )
    form.get_by_label("Fecha y hora (Perú)").fill(when.strftime("%Y-%m-%dT%H:%M"))
    form.get_by_label("Estrategia de estudio").fill("Organizar un diagrama.")
    form.get_by_label("Recursos necesarios").fill("Ficha y cuaderno.")
    form.get_by_label("Criterio de cumplimiento").fill("Puedo identificar evaporación y precipitación.")
    form.get_by_label("Paso 1", exact=True).fill("Identificar los cambios de estado.")
    form.get_by_role("button", name="Añadir submeta").click()
    form.get_by_label("Paso 2", exact=True).fill("Dibujar el ciclo.")
    form.get_by_role("button", name="Guardar meta").click()
    locator = page.get_by_role("button").filter(has_text=title)
    expect(locator).to_be_visible()
    locator.click()
    form.get_by_label("Hecho").first.check()
    form.get_by_label("Estado de la meta").select_option("in_progress")
    form.get_by_role("button", name="Guardar meta").click()
    expect(locator).to_contain_text("En progreso")
    page.get_by_label("Filtrar por asignatura").select_option(sample["offering"])
    expect(page.locator(".week-goal")).to_have_count(1)
    capture(page, "planificador-semanal.png")
    mobile = browser.new_page(viewport={"width": 390, "height": 1100}, storage_state=page.context.storage_state())
    mobile.goto(f"{origin}/espacio/student/planificador", wait_until="networkidle")
    if when.weekday() == 0:
        mobile.get_by_role("button", name="Semana siguiente").click()
    mobile.get_by_label("Filtrar por asignatura").select_option(sample["offering"])
    expect(mobile.get_by_role("button").filter(has_text=title)).to_be_visible()
    assert is_fitted(mobile)
    capture(mobile, "planificador-movil.png", full_page=False)
    mobile.close()
    page.close()


def test_teacher_groups_upload_and_approval(browser, origin, accounts, sample):
    page = login(browser, origin, accounts["teacher"])
    page.get_by_role("link", name="Mis grupos", exact=True).click()
    page.get_by_label("Grupo", exact=True).select_option(sample["section"])
    expect(page.locator(".roster").get_by_text(accounts["student"]["code"], exact=True)).to_be_visible()
    capture(page, "grupos-docente.png")
    page.get_by_role("link", name="Biblioteca", exact=True).click()
    page.get_by_role("button", name="Cargar documento").click()
    form = page.locator(".library-editor")
    title = f"DEMOSTRACIÓN · Ficha de revisión {sample['mark']}"
    form.get_by_label("Asignatura y grado").select_option(sample["context"])
    form.get_by_label("Unidad", exact=True).select_option(label="Agua y ecosistemas")
    form.get_by_label("Tema", exact=True).select_option(label="El ciclo del agua")
    form.get_by_label("Título", exact=True).fill(title)
    form.get_by_label("Autor o procedencia").fill("Material sintético original")
    form.get_by_label("Descripción").fill("Ficha de demostración para verificar el flujo documental.")
    form.get_by_label("Archivo PDF o DOCX").set_input_files({
        "name": "demostracion.docx",
        "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "buffer": docx(title, WATER),
    })
    form.get_by_role("button", name="Enviar a extracción").click()
    button = page.get_by_role("button", name="Aprobar e indexar")
    expect(button).to_be_visible(timeout=15000)
    page.get_by_role("button", name="Revisar texto extraído").click()
    expect(page.get_by_role("region", name="Texto extraído")).to_contain_text("párrafo")
    capture(page, "revision-documental.png")
    button.click()
    expect(page.locator(".library-detail")).to_contain_text("Indexado", timeout=25000)
    capture(page, "biblioteca-curricular.png")
    page.close()


def test_research_lab_real_query(browser, origin, accounts, sample, indexed):
    page = login(browser, origin, accounts["researcher"])
    page.get_by_role("link", name="Laboratorio RAG", exact=True).click()
    expect(page.get_by_role("heading", name="Laboratorio RAG")).to_be_visible()
    page.get_by_label("Asignatura y grado").select_option(sample["context"])
    page.get_by_label("Unidad", exact=True).select_option(label="Agua y ecosistemas")
    page.get_by_label("Tema", exact=True).select_option(label="El ciclo del agua")
    page.get_by_label("Consulta", exact=True).fill("¿Cómo se condensa el vapor para formar nubes?")
    page.get_by_role("button", name="Buscar fragmentos").click()
    expect(page.get_by_role("heading", name="Fragmentos recuperados")).to_be_visible(timeout=20000)
    expect(page.get_by_text("Versión 1 · p. 1", exact=True)).to_be_visible()
    expect(page.get_by_text("Similitud", exact=False).first).to_be_visible()
    assert is_fitted(page)
    capture(page, "laboratorio-rag.png")
    page.close()
