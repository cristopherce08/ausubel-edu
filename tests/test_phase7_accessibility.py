"""Auditoría integral de experiencia de usuario, accesibilidad y diseño responsivo en los cuatro portales."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://localhost:4280"


def _creds():
    path = ROOT / ".local/demo-credentials.json"
    return {row["role"]: row for row in json.loads(path.read_text())}


def _audit_dom(page, route_label: str, viewport: str) -> dict:
    return page.evaluate(
        """({routeLabel, viewport}) => {
            const overflow = document.documentElement.scrollWidth - window.innerWidth;
            const unlabeledInputs = [];
            for (const el of document.querySelectorAll('input, select, textarea')) {
                const style = getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden' || el.type === 'hidden') continue;
                const hasLabel = (el.labels && el.labels.length > 0) || !!el.getAttribute('aria-label') || !!el.getAttribute('aria-labelledby');
                if (!hasLabel) unlabeledInputs.push(el.tagName + ':' + (el.id || el.name || el.type));
            }
            const namelessButtons = [];
            for (const btn of document.querySelectorAll('button, a[href]')) {
                const style = getComputedStyle(btn);
                if (style.display === 'none' || style.visibility === 'hidden') continue;
                const txt = (btn.innerText || btn.textContent || '').trim();
                const aria = (btn.getAttribute('aria-label') || btn.getAttribute('title') || '').trim();
                if (!txt && !aria) namelessButtons.push(btn.tagName + ':' + btn.className);
            }
            const h1 = document.querySelector('h1');
            return {
                route: routeLabel,
                viewport,
                lang: document.documentElement.lang,
                overflowPx: overflow,
                h1Text: h1 ? h1.innerText.trim() : null,
                unlabeledInputs,
                namelessButtons,
            };
        }""",
        {"routeLabel": route_label, "viewport": viewport},
    )


def _login_ui(page, code: str, password: str) -> None:
    page.goto(ORIGIN, wait_until="networkidle")
    page.locator("#code").fill(code)
    page.locator("#password").fill(password)
    page.locator('button[type="submit"]').click()
    page.wait_for_url("**/espacio/**", timeout=15000)
    page.wait_for_load_state("networkidle")


def test_phase7_ux_accessibility_and_manual_screenshots():
    creds = _creds()
    screens = ROOT / ".local/qa-phase7/screens"
    screens.mkdir(parents=True, exist_ok=True)
    audit_rows = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            # 1. Revisión de ingreso, teclado, reduced-motion y alerta de error
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
            page = ctx.new_page()
            page.goto(ORIGIN, wait_until="networkidle")
            page.screenshot(path=str(screens / "00-ingreso-desktop.png"), full_page=True)
            login_audit = _audit_dom(page, "/ingreso", "desktop")
            assert login_audit["lang"].startswith("es")
            assert login_audit["overflowPx"] <= 1
            assert not login_audit["unlabeledInputs"]
            assert not login_audit["namelessButtons"]
            assert login_audit["h1Text"]

            # Navegación por teclado (Tab) y región alert accesible ante error real
            page.keyboard.press("Tab")
            assert page.evaluate("() => document.activeElement?.tagName") in {"A", "INPUT", "BUTTON"}
            page.locator("#code").fill("INCORRECTO-00")
            page.locator("#password").fill("clave-invalida-de-prueba")
            page.locator('button[type="submit"]').click()
            alert = page.locator('[role="alert"]')
            alert.wait_for(state="visible", timeout=10000)
            assert len(alert.inner_text().strip()) > 5
            reduced_dur = page.evaluate(
                "() => parseFloat(getComputedStyle(document.querySelector('.button')).transitionDuration)"
            )
            assert reduced_dur <= 0.05
            audit_rows.append(login_audit)
            ctx.close()

            # 2. Auditoría completa en Desktop (1280x800) y Móvil (390x844) para los 4 portales
            portal_targets = [
                ("student", [
                    ("", "01-estudiante-inicio.png"),
                    ("planificador", "02-estudiante-planificador.png"),
                    ("estudio", "03-estudiante-espacio.png"),
                    ("trayectoria", "04-estudiante-trayectoria.png"),
                    ("cuestionarios", "05-estudiante-cuestionarios.png"),
                    ("biblioteca", "06-estudiante-biblioteca.png"),
                ]),
                ("teacher", [
                    ("", "10-docente-inicio.png"),
                    ("mis-grupos", "11-docente-grupos.png"),
                    ("seguimiento", "12-docente-seguimiento.png"),
                    ("biblioteca", "13-docente-biblioteca.png"),
                ]),
                ("researcher", [
                    ("", "20-investigador-inicio.png"),
                    ("investigacion", "21-investigador-centro.png"),
                    ("estadistica", "22-investigador-estadistica.png"),
                    ("pedagogia", "23-investigador-pedagogia.png"),
                    ("programa", "24-investigador-programa.png"),
                    ("laboratorio", "25-investigador-rag.png"),
                    ("biblioteca", "26-investigador-biblioteca.png"),
                ]),
                ("admin", [
                    ("", "30-admin-inicio.png"),
                    ("cuentas", "31-admin-cuentas.png"),
                    ("academico", "32-admin-academico.png"),
                    ("grupos", "33-admin-grupos.png"),
                    ("investigacion", "34-admin-centro.png"),
                    ("biblioteca", "35-admin-biblioteca.png"),
                ]),
            ]

            for role, views in portal_targets:
                # Desktop
                dctx = browser.new_context(viewport={"width": 1280, "height": 800})
                dpage = dctx.new_page()
                _login_ui(dpage, creds[role]["code"], creds[role]["password"])
                for subpath, shot in views:
                    url = f"{ORIGIN}/espacio/{role}" + (f"/{subpath}" if subpath else "")
                    dpage.goto(url, wait_until="networkidle")
                    dpage.wait_for_timeout(350)
                    row = _audit_dom(dpage, f"/espacio/{role}/{subpath}".rstrip("/"), "desktop")
                    assert row["overflowPx"] <= 1, f"Desbordamiento horizontal en desktop {row['route']}: {row['overflowPx']}px"
                    assert not row["unlabeledInputs"], f"Entradas sin etiqueta en {row['route']}: {row['unlabeledInputs']}"
                    assert not row["namelessButtons"], f"Botones sin nombre en {row['route']}: {row['namelessButtons']}"
                    assert row["h1Text"], f"Falta h1 en {row['route']}"
                    audit_rows.append(row)
                    # En listados largos de demostración, capturar 1280x800 limpio para legibilidad de manuales.
                    full = not (subpath in {"", "cuentas", "academico", "grupos", "biblioteca", "programa"})
                    dpage.screenshot(path=str(screens / shot), full_page=full)
                dctx.close()

                # Mobile (todas las vistas de cada portal)
                mctx = browser.new_context(viewport={"width": 390, "height": 844})
                mpage = mctx.new_page()
                _login_ui(mpage, creds[role]["code"], creds[role]["password"])
                for subpath, _ in views:
                    url = f"{ORIGIN}/espacio/{role}" + (f"/{subpath}" if subpath else "")
                    mpage.goto(url, wait_until="networkidle")
                    mpage.wait_for_timeout(350)
                    row = _audit_dom(mpage, f"/espacio/{role}/{subpath}".rstrip("/"), "mobile")
                    assert row["overflowPx"] <= 1, f"Desbordamiento horizontal en móvil {row['route']}: {row['overflowPx']}px"
                    assert not row["unlabeledInputs"], f"Entradas sin etiqueta en móvil {row['route']}: {row['unlabeledInputs']}"
                    assert not row["namelessButtons"], f"Botones sin nombre en móvil {row['route']}: {row['namelessButtons']}"
                    audit_rows.append(row)
                    if not subpath:
                        mpage.screenshot(path=str(screens / f"mobile-{role}.png"), full_page=False)
                mctx.close()
        finally:
            browser.close()

    (ROOT / ".local/qa-phase7/accessibility-audit.json").write_text(
        json.dumps({"total_checks": len(audit_rows), "checks": audit_rows}, indent=2, ensure_ascii=False) + "\n"
    )
