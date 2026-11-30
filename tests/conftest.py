import json
import os
from pathlib import Path
import ssl

import httpx
import pytest


ROOT = Path(__file__).resolve().parents[1]


class DemoCredentials(dict[str, str]):
    def __repr__(self):
        return f"DemoCredentials(code={self['code']!r})"


@pytest.fixture(scope="session")
def origin():
    return os.environ.get("AUSUBEL_TEST_ORIGIN", "http://localhost:4280")


@pytest.fixture(scope="session")
def accounts(origin):
    filename = "institutional-credentials.json" if origin.startswith("https:") else "demo-credentials.json"
    path = ROOT / ".local" / filename
    return {
        item["role"]: DemoCredentials(code=item["code"], password=item["password"])
        for item in json.loads(path.read_text())
    }


@pytest.fixture
def client(origin):
    verify = ssl.create_default_context(cafile=str(ROOT / ".local/tls/localhost.crt")) if origin.startswith("https:") else True
    with httpx.Client(base_url=origin, verify=verify, trust_env=False, timeout=10) as client:
        yield client
