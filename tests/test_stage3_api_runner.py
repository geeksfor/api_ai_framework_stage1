from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.models import ApiCase
from ai_api_framework.stage3.registry import ApiRegistry


def _write_stage2_assets(tmp_path: Path) -> tuple[Path, Path]:
    api_index = {
        "title": "test-api",
        "servers": ["https://example.test"],
        "items": [
            {"operation_id": "login", "method": "POST", "path": "/login", "summary": "login", "tags": ["auth"]},
            {"operation_id": "get_profile", "method": "GET", "path": "/profile", "summary": "get profile", "tags": ["user"]},
        ],
    }
    inferred = [
        {"api_name": "login", "confidence": 0.9, "review_status": "approved"},
        {"api_name": "get_profile", "confidence": 0.9, "review_status": "approved"},
    ]
    api_index_path = tmp_path / "api_index.json"
    api_inferred_path = tmp_path / "api_inferred.json"
    api_index_path.write_text(json.dumps(api_index), encoding="utf-8")
    api_inferred_path.write_text(json.dumps(inferred), encoding="utf-8")
    return api_index_path, api_inferred_path


def test_api_runner_executes_case(executor, tmp_path: Path):
    api_index_path, api_inferred_path = _write_stage2_assets(tmp_path)
    registry = ApiRegistry.from_files(str(api_index_path), str(api_inferred_path))
    runner = ApiRunner(executor=executor, registry=registry)

    result = runner.run_case(
        ApiCase(
            api_name="login",
            request_overrides={"json_body": {"username": "alice", "password": "pwd"}},
            extract={"token": "$.data.token"},
            assertions=[{"type": "status_code", "expected": 200}],
        )
    )
    assert result.response_data.status_code == 200
    assert result.extracted["token"] == "test-token"
