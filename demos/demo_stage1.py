from __future__ import annotations

from pathlib import Path

import httpx

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.client.models import HttpRequestData
from ai_api_framework.core.config.settings import load_settings
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.logging.logger import init_logger
from ai_api_framework.core.runner.api_executor import ApiExecutor


def build_mock_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login" and request.method == "POST":
            payload = {"code": 0, "message": "ok", "data": {"token": "demo-token-123", "user_id": 1001}}
            return httpx.Response(200, json=payload)

        if request.url.path == "/profile" and request.method == "GET":
            auth = request.headers.get("Authorization")
            if auth != "Bearer demo-token-123":
                return httpx.Response(401, json={"code": 401, "message": "unauthorized"})
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "user_id": 1001,
                        "name": "demo-user",
                        "roles": ["tester", "admin"],
                    },
                },
            )

        return httpx.Response(404, json={"code": 404, "message": "not found"})

    return httpx.MockTransport(handler)


def main() -> None:
    settings = load_settings()
    logger = init_logger(settings)
    logger.info("Starting stage1 demo...")

    outputs_dir = Path(settings.outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    client = HttpClient(
        base_url=settings.base_url,
        http_settings=settings.http,
        transport=build_mock_transport(),
    )
    context = ContextManager()
    assertion_engine = AssertionEngine()
    extractor = Extractor()
    evidence_writer = EvidenceWriter(outputs_dir=settings.outputs_dir)
    executor = ApiExecutor(
        client=client,
        context=context,
        assertion_engine=assertion_engine,
        extractor=extractor,
        evidence_writer=evidence_writer,
    )

    executor.execute(
        step_name="login",
        request_data=HttpRequestData(
            step_name="login",
            method="POST",
            url="/login",
            json_body={"username": "tester", "password": "secret"},
        ),
        assertions=[
            {"type": "status_code", "expected": 200},
            {"type": "jsonpath_equals", "path": "$.code", "expected": 0},
            {"type": "jsonpath_not_empty", "path": "$.data.token"},
            {"type": "jsonpath_type", "path": "$.data.user_id", "expected": "int"},
        ],
        extract_rules={
            "token": "$.data.token",
            "user_id": "$.data.user_id",
        },
    )

    executor.execute(
        step_name="get_profile",
        request_data=HttpRequestData(
            step_name="get_profile",
            method="GET",
            url="/profile",
            headers={"Authorization": "Bearer ${token}"},
        ),
        assertions=[
            {"type": "status_code", "expected": 200},
            {"type": "jsonpath_equals", "path": "$.data.user_id", "expected": 1001},
            {"type": "jsonpath_contains", "path": "$.data.roles", "expected": "admin"},
            {"type": "jsonpath_length", "path": "$.data.roles", "expected": {"ge": 2}},
            {
                "type": "schema_required",
                "path": "$.data",
                "expected": {
                    "required": ["user_id", "name", "roles"],
                    "properties": {
                        "user_id": "int",
                        "name": "str",
                        "roles": "list",
                    },
                },
            },
        ],
    )

    report_path = evidence_writer.finalize(summary_extra={"final_context": context.snapshot()})
    logger.info("Demo finished. Report written to {}", report_path)


if __name__ == "__main__":
    main()
