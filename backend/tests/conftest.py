"""Test setup: isolated data dir, no scheduler, and no network access at all.

Every outbound HTTP call fails like an offline machine would, so the tests also
prove that DropAI degrades gracefully (template texts, missing signals) instead
of inventing data.
"""
import os
import tempfile

os.environ["DROPAI_DATA_DIR"] = tempfile.mkdtemp(prefix="dropai-test-")
os.environ["DROPAI_SCHEDULER_ENABLED"] = "false"
os.environ.pop("DROPAI_API_TOKEN", None)

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402


def _offline(self, request):  # noqa: ARG001
    raise httpx.ConnectError("network disabled in tests", request=request)


httpx.HTTPTransport.handle_request = _offline

from app import llm  # noqa: E402
from app.db import engine, init_db  # noqa: E402
from app.main import app  # noqa: E402,F401  (registers agents and executors)


@pytest.fixture(autouse=True)
def fresh_db():
    SQLModel.metadata.drop_all(engine)
    init_db()
    llm._status_cache.update(at=0, value=None)
    yield


@pytest.fixture
def session():
    with Session(engine, expire_on_commit=False) as s:
        yield s


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c
