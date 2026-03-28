from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.config.settings import HttpSettings
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.runner.api_executor import ApiExecutor


@pytest.fixture
def outputs_dir(tmp_path: Path) -> Path:
    out = tmp_path / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    return out


@pytest.fixture
def mock_transport() -> httpx.MockTransport:
    state = {"retry_counter": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/hello" and request.method == "GET":
            return httpx.Response(200, json={"message": "world"})

        if request.url.path == "/retry" and request.method == "GET":
            state["retry_counter"] += 1
            if state["retry_counter"] < 2:
                return httpx.Response(500, json={"message": "temporary error"})
            return httpx.Response(200, json={"message": "ok after retry"})

        if request.url.path == "/login" and request.method == "POST":
            return httpx.Response(
                200,
                json={"code": 0, "data": {"token": "test-token", "user": {"id": 101, "name": "alice"}}},
            )

        if request.url.path == "/profile" and request.method == "GET":
            auth = request.headers.get("Authorization")
            if auth != "Bearer test-token":
                return httpx.Response(401, json={"code": 401, "message": "unauthorized"})
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {"user_id": 101, "nickname": "alice", "roles": ["user", "qa"]},
                },
            )

        return httpx.Response(404, json={"message": "not found"})

    return httpx.MockTransport(handler)


@pytest.fixture
def http_settings() -> HttpSettings:
    return HttpSettings(
        timeout=1.0,
        retry_attempts=3,
        retry_wait_seconds=0.01,
        retry_statuses=[500, 502, 503, 504],
        default_headers={"User-Agent": "pytest-client"},
    )


@pytest.fixture
def executor(mock_transport: httpx.MockTransport, http_settings: HttpSettings, outputs_dir: Path) -> ApiExecutor:
    client = HttpClient(base_url="https://example.test", http_settings=http_settings, transport=mock_transport)
    context = ContextManager()
    assertion_engine = AssertionEngine()
    extractor = Extractor()
    evidence_writer = EvidenceWriter(outputs_dir=str(outputs_dir))
    return ApiExecutor(
        client=client,
        context=context,
        assertion_engine=assertion_engine,
        extractor=extractor,
        evidence_writer=evidence_writer,
    )
