import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
import pytest


PAGES = {
    "student": "Mi espacio de estudio",
    "teacher": "Acompañamiento docente",
    "researcher": "Espacio de investigación",
    "admin": "Administración local",
}


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(channel=os.environ.get("AUSUBEL_BROWSER_CHANNEL", "chrome"))
        yield instance
        instance.close()


def capture(page, filename, *, full_page=True):
    directory = os.environ.get("AUSUBEL_SCREENSHOT_DIR")
    if directory:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=path / filename, full_page=full_page, animations="disabled")


def is_fitted(page):
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("role", PAGES)
def test_personalized_workspaces_and_logout(browser, origin, accounts, role):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(origin, wait_until="networkidle")
    expect(page.get_by_role("heading", name="Inicia sesión")).to_be_visible()
    if role == "student":
        capture(page, "ingreso-escritorio.png")
    credentials = accounts[role]
    page.get_by_label("Código de acceso").fill(credentials["code"])
    try:
        page.get_by_label("Contraseña", exact=True).fill(credentials["password"])
    except PlaywrightError:
        pytest.fail("El campo de contraseña de demostración no se pudo rellenar", pytrace=False)
    page.get_by_role("button", name="Ingresar", exact=True).click()
    expect(page.get_by_role("heading", name=PAGES[role])).to_be_visible()
    assert is_fitted(page)
    page.get_by_role("link", name="Guía del espacio").click()
    expect(page.locator("#guia")).to_be_focused()
    assert page.url.endswith(f"/espacio/{role}")
    if role == "admin":
        expect(page.get_by_text("Disponible", exact=True)).to_have_count(4)
        with page.expect_response(lambda response: response.url.endswith("/api/health/services")) as refresh:
            page.get_by_role("button", name="Actualizar").click()
        assert refresh.value.status == 200
        expect(page.get_by_text("Disponible", exact=True)).to_have_count(4)
    capture(page, f"espacio-{role}.png")
    if role == "student":
        page.goto(f"{origin}/espacio/admin")
        expect(page.get_by_role("heading", name=PAGES[role])).to_be_visible()
        assert page.url.endswith("/espacio/student")
    page.get_by_role("button", name="Cerrar sesión").click()
    expect(page.get_by_role("heading", name="Inicia sesión")).to_be_visible()
    assert not errors
    page.close()


def test_mobile_validation_keyboard_and_local_assets(browser, origin):
    page = browser.new_page(viewport={"width": 375, "height": 812}, reduced_motion="reduce")
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.goto(origin, wait_until="networkidle")
    expect(page.get_by_role("heading", name="Inicia sesión")).to_be_visible()
    assert is_fitted(page)
    assert all(url.startswith(f"{origin}/") for url in requests)
    assert page.evaluate("document.fonts.size") > 0
    capture(page, "ingreso-movil.png")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Saltar al inicio de sesión")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("main")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_label("Código de acceso")).to_be_focused()
    submit = page.get_by_role("button", name="Ingresar", exact=True)
    submit.click()
    expect(page.get_by_role("alert")).to_have_text("Ingresa tu código y tu contraseña.")
    expect(page.get_by_label("Código de acceso")).to_have_attribute("aria-invalid", "true")
    page.get_by_label("Código de acceso").fill(f"UNKNOWN-{uuid4().hex[:12]}")
    password = page.get_by_label("Contraseña", exact=True)
    password.fill("intento ficticio")
    page.get_by_role("button", name="Mostrar contraseña").click()
    expect(password).to_have_attribute("type", "text")
    page.get_by_role("button", name="Ocultar contraseña").click()
    expect(password).to_have_attribute("type", "password")
    submit.click()
    expect(page.get_by_role("alert")).to_have_text("El código o la contraseña no coinciden.")
    page.get_by_text("¿Necesitas ayuda para ingresar?").click()
    expect(page.get_by_text("Pide al responsable", exact=False)).to_be_visible()
    page.close()
