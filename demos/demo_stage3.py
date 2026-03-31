from __future__ import annotations

import json
from pathlib import Path

import httpx

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.config.settings import load_settings
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.logging.logger import init_logger
from ai_api_framework.core.runner.api_executor import ApiExecutor
from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.flow_engine import FlowEngine
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage3.step_executor import StepExecutor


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
                    "data": {"user_id": 1001, "name": "demo-user", "roles": ["tester", "admin"]},
                },
            )
        return httpx.Response(404, json={"code": 404, "message": "not found"})

    return httpx.MockTransport(handler)


def ensure_stage2_assets(base_dir: Path) -> tuple[Path, Path]:
    generated_dir = base_dir / "swagger" / "generated"
    generated_dir.mkdir(parents=True, exist_ok=True)

    api_index_path = generated_dir / "api_index.json"
    api_inferred_path = generated_dir / "api_inferred.json"

    if not api_index_path.exists():
        api_index = {
            "title": "Stage3 Demo API",
            "servers": ["https://example.test"],
            "items": [
                {"operation_id": "login", "method": "POST", "path": "/login", "summary": "login", "tags": ["auth"]},
                {"operation_id": "get_profile", "method": "GET", "path": "/profile", "summary": "get profile", "tags": ["user"]},
            ],
        }
        api_index_path.write_text(json.dumps(api_index, ensure_ascii=False, indent=2), encoding="utf-8")

    if not api_inferred_path.exists():
        api_inferred = [
            {"api_name": "login", "confidence": 0.92, "review_status": "approved"},
            {"api_name": "get_profile", "confidence": 0.91, "review_status": "approved"},
        ]
        api_inferred_path.write_text(json.dumps(api_inferred, ensure_ascii=False, indent=2), encoding="utf-8")

    return api_index_path, api_inferred_path


def main() -> None:
    settings = load_settings()
    logger = init_logger(settings)
    logger.info("Starting stage3 demo...")

    project_root = Path(__file__).resolve().parents[1]
    api_index_path, api_inferred_path = ensure_stage2_assets(project_root)

    client = HttpClient(
        base_url=settings.base_url or "https://example.test",
        http_settings=settings.http,
        transport=build_mock_transport(),
    )
    context = ContextManager()
    evidence_writer = EvidenceWriter(outputs_dir=settings.outputs_dir)
    executor = ApiExecutor(
        client=client,
        context=context,
        assertion_engine=AssertionEngine(),
        extractor=Extractor(),
        evidence_writer=evidence_writer,
    )

    registry = ApiRegistry.from_files(str(api_index_path), str(api_inferred_path))
    api_runner = ApiRunner(executor=executor, registry=registry)
    step_executor = StepExecutor(api_runner=api_runner, evidence_writer=evidence_writer)
    flow_engine = FlowEngine(step_executor=step_executor, context=context, evidence_writer=evidence_writer)

    flow_file = project_root / "cases" / "approved" / "flow" / "demo_login_profile_flow.yaml"
    result = flow_engine.run_flow_file(flow_file)
    logger.info("Stage3 demo finished: flow={} status={}", result.flow_name, result.status)


if __name__ == "__main__":
    main()
