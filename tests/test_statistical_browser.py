from pathlib import Path
import re

from playwright.sync_api import expect

from test_browser import browser, capture, is_fitted
from test_phase2_browser import login
from test_statistical_lab import persisted


def test_ae14_lab_navigation_graphs_and_download(browser, origin, accounts):
    profile, study, _, _ = persisted(origin)
    page=login(browser,origin,accounts["researcher"])
    page.get_by_role("link",name="Laboratorio estadístico",exact=True).click()
    expect(page.get_by_role("heading",name="Laboratorio estadístico")).to_be_visible()
    page.get_by_role("combobox",name="Estudio",exact=True).select_option(value=study["id"])
    expect(page.get_by_role("heading",name="Depuración e inclusión")).to_be_visible()
    page.get_by_role("button",name="Ejecutar análisis").click()
    expect(page.get_by_text("Ejecución guardada y vinculada a su informe.")).to_be_visible()
    assert is_fitted(page)
    capture(page,"06-depuracion.png")
    page.get_by_role("button",name="Descriptivos",exact=True).click()
    expect(page.get_by_role("heading",name="Estadística descriptiva")).to_be_visible()
    expect(page.get_by_role("img",name="Trayectorias por par",exact=False)).to_be_visible()
    if profile=="demo":
        page.get_by_label("Resaltar un par").select_option(index=1)
        expect(page.locator("svg .highlight")).to_have_count(1)
    capture(page,"06-descriptivos.png")
    page.get_by_role("button",name="Supuestos",exact=True).click()
    expect(page.get_by_role("heading",name="Advertencias metodológicas")).to_be_visible()
    expect(page.get_by_role("img",name="Gráfico Q-Q",exact=False)).to_be_visible()
    capture(page,"06-supuestos.png")
    page.get_by_role("button",name="Hipótesis",exact=True).click()
    expect(page.get_by_role("heading",name="Matriz de contraste")).to_be_visible()
    expect(page.get_by_role("rowheader",name="HG · PAAR global")).to_be_visible()
    expect(page.get_by_text("Supuestos por revisar",exact=True).first).to_be_visible()
    capture(page,"06-hipotesis.png")
    page.get_by_role("button",name="Tamaños del efecto",exact=True).click()
    expect(page.get_by_role("heading",name="Magnitud del cambio")).to_be_visible()
    assert page.locator("svg text").filter(has_text=re.compile(r"^-0$")).count() == 0
    capture(page,"06-efectos.png")
    page.get_by_role("button",name="Evaluación tecnológica",exact=True).click()
    expect(page.get_by_role("heading",name="Evaluación tecnológica")).to_be_visible()
    if profile=="demo":
        expect(page.get_by_role("rowheader",name="Frío · Secuencial")).to_be_visible()
        expect(page.get_by_role("cell",name=re.compile(r"^3[,.]?003$")).first).to_be_visible()
    capture(page,"06-tecnologia.png")

    mobile=browser.new_page(viewport={"width":390,"height":875}, storage_state=page.context.storage_state())
    mobile.goto(page.url, wait_until="networkidle")
    mobile.get_by_role("combobox",name="Estudio",exact=True).select_option(value=study["id"])
    expect(mobile.get_by_role("heading",name="Depuración e inclusión")).to_be_visible()
    mobile.get_by_role("button",name="Supuestos",exact=True).click()
    expect(mobile.get_by_role("heading",name="Supuestos sobre las diferencias")).to_be_visible()
    mobile.get_by_role("heading",name="Supuestos sobre las diferencias").evaluate("(element) => element.scrollIntoView({block:'start'})")
    assert is_fitted(mobile)
    capture(mobile,"06-supuestos-movil.png",full_page=False)
    mobile.close()
    page.get_by_role("button",name="Informes e historial",exact=True).click()
    page.get_by_label("Finalidad de descarga").fill("QA-INFORME-DEMOSTRACION")
    with page.expect_download() as response:
        page.get_by_role("button",name="Descargar",exact=True).click()
    path=Path(response.value.path())
    assert response.value.suggested_filename.endswith(".pdf") and path.read_bytes().startswith(b"%PDF-")
    expect(page.get_by_text("Descarga registrada.",exact=True)).to_be_visible()
    capture(page,"06-informes.png")
    page.close()
