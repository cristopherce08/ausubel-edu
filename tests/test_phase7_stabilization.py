from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import secrets
from uuid import uuid4

from playwright.sync_api import expect

from conftest import DemoCredentials
from test_browser import browser, capture, is_fitted
from test_phase2 import client_for, indexed, request, sample, scoped
from test_phase2_browser import login
from test_phase3 import QUERY, turn


def test_admin_preheat_and_runtime_api_and_browser(browser, origin, accounts, sample):
    request(sample["student"], "GET", "health/tutor", 403)
    request(sample["student"], "POST", "health/preheat", 403)
    request(sample["teacher"], "POST", "health/preheat", 403)

    preheat = request(sample["admin"], "POST", "health/preheat").json()
    assert preheat["ollama_available"] is True
    assert preheat["chat_loaded"] is True and preheat["embed_loaded"] is True
    assert preheat["preparation_state"] == "ready"
    assert preheat["incident"] is None
    assert preheat["last_preheat_duration_ms"] >= 0

    runtime = request(sample["admin"], "GET", "health/tutor").json()
    assert runtime["queue"]["concurrency_limit"] == 2
    assert runtime["queue"]["queue_limit"] == 6

    if origin.startswith("http:"):
        page = login(browser, origin, accounts["admin"])
        expect(page.get_by_role("heading", name="Preparación de modelos locales")).to_be_visible()
        expect(page.get_by_text("Disponible", exact=True)).to_have_count(4)
        page.get_by_role("button", name="Precalentar modelos", exact=True).click()
        expect(page.get_by_text("Modelos preparados en", exact=False)).to_be_visible(timeout=25000)
        expect(page.get_by_text("Modelos en memoria", exact=True)).to_be_visible()
        expect(page.get_by_text("Sin incidencias registradas", exact=True)).to_be_visible()
        assert is_fitted(page)
        capture(page, "07-admin-precalentamiento.png")
        page.close()


def test_bounded_queue_stages_and_backpressure(sample, indexed):
    with ExitStack() as stack:
        operators = []
        for _ in range(10):
            secret = secrets.token_urlsafe(22)
            account = request(sample["admin"], "POST", "academic/accounts", 201, json={
                "password": secret, "role": "researcher",
            }).json()
            client = stack.enter_context(client_for(sample["origin"]))
            request(client, "POST", "auth/login", json=DemoCredentials(code=account["code"], password=secret))
            operators.append(client)

        request(sample["admin"], "POST", "health/preheat")

        def run_query(client, text):
            reply, stages = turn(client, "tutor/lab/turns", text, **scoped(sample))
            return reply, stages

        with ThreadPoolExecutor(max_workers=4) as pool:
            burst4 = [pool.submit(run_query, operators[i], QUERY) for i in range(4)]
            results4 = [f.result() for f in burst4]

        assert all(reply["status"] == "ready" for reply, _ in results4)
        assert any("queued" in stages for _, stages in results4)
        assert any(reply["metrics"]["queue_outcome"] == "queued" for reply, _ in results4)

        with ThreadPoolExecutor(max_workers=10) as pool:
            burst10 = [pool.submit(run_query, operators[i], QUERY) for i in range(10)]
            results10 = [f.result() for f in burst10]

        outcomes10 = [reply["metrics"]["queue_outcome"] if reply.get("metrics") else reply["status"] for reply, _ in results10]
        assert any(outcome in {"queue_full", "capacity"} or reply["status"] == "failed" for outcome, (reply, _) in zip(outcomes10, results10))
        assert sum(reply["status"] == "ready" for reply, _ in results10) >= 8
