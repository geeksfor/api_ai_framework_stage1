from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.flow_engine import FlowEngine
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage3.step_executor import StepExecutor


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


def test_flow_engine_runs_login_profile_flow(executor, tmp_path: Path):
    api_index_path, api_inferred_path = _write_stage2_assets(tmp_path)
    registry = ApiRegistry.from_files(str(api_index_path), str(api_inferred_path))
    api_runner = ApiRunner(executor=executor, registry=registry)
    step_executor = StepExecutor(api_runner=api_runner, evidence_writer=executor.evidence_writer)
    engine = FlowEngine(step_executor=step_executor, context=executor.context, evidence_writer=executor.evidence_writer)

    flow_file = tmp_path / "flow.yaml"
    flow_file.write_text(
        """
flow_name: login_profile
context:
  username: alice
  password: pwd
steps:
  - name: login
    api: login
    request_overrides:
      json_body:
        username: ${username}
        password: ${password}
    extract:
      token: $.data.token
    assertions:
      - type: status_code
        expected: 200
  - name: profile
    api: get_profile
    when: ${token} != None
    request_overrides:
      headers:
        Authorization: Bearer ${token}
    assertions:
      - type: status_code
        expected: 200
      - type: jsonpath_equals
        path: $.data.user_id
        expected: 101
""".strip(),
        encoding="utf-8",
    )

    result = engine.run_flow_file(flow_file)
    assert result.status == "passed"
    assert len(result.steps) == 2
    assert result.steps[1].status == "passed"
