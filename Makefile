.PHONY: check configure-demo configure-institutional start-demo start-institutional start-automation stop-demo stop-institutional stop-automation status preheat-demo preheat-institutional scenarios-demo sustentacion test-smoke test-security test-full backup-demo backup-institutional verify-demo verify-institutional automation-backup-sync retention-preview-demo retention-preview-institutional protect-demo-preview protect-institutional-preview keys-status release-rc

UV_TEST := uv run --no-project --python 3.12 --with-requirements tests/requirements.txt pytest -q --tb=short
UV_UNIT := uv run --no-project --python 3.12 --with-requirements backend/requirements.txt --with pytest pytest -q --tb=short
UV_CRYPTO := uv run --no-project --python 3.12 --with cryptography python

check:
	python3 scripts/preflight.py

configure-demo:
	python3 scripts/configure.py
	python3 scripts/demo-credentials.py
	python3 scripts/phase4-keys.py ensure

configure-institutional:
	./scripts/local-tls.sh
	python3 scripts/configure.py --institutional
	python3 scripts/demo-credentials.py --institutional
	python3 scripts/phase4-keys.py ensure

start-demo: configure-demo
	docker compose --profile demo up -d --build --wait
	python3 scripts/preflight.py --strict

start-institutional: configure-institutional
	docker compose --env-file .local/institutional.env --profile institutional up -d --build --wait
	python3 scripts/preflight.py --strict

start-automation: configure-demo
	docker compose --profile demo --profile automation up -d --build --wait
	python3 scripts/n8n-bootstrap.py

stop-demo:
	docker compose --profile demo down

stop-automation:
	docker compose --profile demo --profile automation down

stop-institutional:
	docker compose --env-file .local/institutional.env --profile institutional down

status:
	docker compose --profile demo ps
	docker compose --env-file .local/institutional.env --profile institutional ps
	python3 scripts/phase4-keys.py status

preheat-demo:
	docker compose --profile demo exec -T backend python -c "import asyncio,json; from app.tutor.warmup import run_preheat; from app.config import get_settings; print(json.dumps(asyncio.run(run_preheat(get_settings())), indent=2))"

preheat-institutional:
	docker compose --env-file .local/institutional.env --profile institutional exec -T backend python -c "import asyncio,json; from app.tutor.warmup import run_preheat; from app.config import get_settings; print(json.dumps(asyncio.run(run_preheat(get_settings())), indent=2))"

scenarios-demo:
	uv run --no-project --python 3.12 --with-requirements tests/requirements.txt python scripts/demo-scenarios.py --profile demo

sustentacion:
	uv run --no-project --python 3.12 --with-requirements tests/requirements.txt python scripts/sustentacion.py --profile demo

test-smoke:
	$(UV_TEST) tests/test_foundation.py tests/test_tutor_queue.py

test-security:
	$(UV_UNIT) tests/test_phase7_crypto_unit.py tests/test_phase7_retention_unit.py
	$(UV_TEST) tests/test_phase7_security.py

test-full:
	$(UV_UNIT) tests/test_phase7_crypto_unit.py tests/test_phase7_retention_unit.py
	$(UV_TEST) tests/test_foundation.py tests/test_tutor_queue.py tests/test_phase7_security.py tests/test_phase7_stabilization.py tests/test_phase2.py tests/test_phase3.py tests/test_phase4.py tests/test_research_scoring.py tests/test_research_workflow.py tests/test_statistical_engine.py tests/test_statistical_lab.py

backup-demo:
	$(UV_CRYPTO) scripts/protected-backup.py demo create

backup-institutional:
	$(UV_CRYPTO) scripts/protected-backup.py institutional create

verify-demo:
	$(UV_CRYPTO) scripts/protected-backup.py demo verify

verify-institutional:
	$(UV_CRYPTO) scripts/protected-backup.py institutional verify

automation-backup-sync:
	uv run --no-project --python 3.12 --with-requirements tests/requirements.txt python scripts/automation-backup-sync.py

retention-preview-demo:
	python3 scripts/retention.py --profile demo

retention-preview-institutional:
	python3 scripts/retention.py --profile institutional

protect-demo-preview:
	python3 scripts/protect-historical.py --profile demo

protect-institutional-preview:
	python3 scripts/protect-historical.py --profile institutional

keys-status:
	python3 scripts/phase4-keys.py status

release-rc:
	python3 scripts/build-release.py
