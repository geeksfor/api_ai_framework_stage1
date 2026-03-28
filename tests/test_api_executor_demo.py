from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.core.client.models import HttpRequestData


def test_api_executor_login_then_profile(executor, outputs_dir: Path):
    executor.execute(
        step_name="login",
        request_data=HttpRequestData(
            step_name="login",
            method="POST",
            url="/login",
            json_body={"username": "alice", "password": "pwd"},
        ),
        assertions=[
            {"type": "status_code", "expected": 200},
            {"type": "jsonpath_equals", "path": "$.code", "expected": 0},
            {"type": "jsonpath_not_empty", "path": "$.data.token"},
        ],
        extract_rules={
            "token": "$.data.token",
            "user_id": "$.data.user.id",
        },
    )

    response = executor.execute(
        step_name="profile",
        request_data=HttpRequestData(
            step_name="profile",
            method="GET",
            url="/profile",
            headers={"Authorization": "Bearer ${token}"},
        ),
        assertions=[
            {"type": "status_code", "expected": 200},
            {"type": "jsonpath_equals", "path": "$.data.user_id", "expected": 101},
            {"type": "jsonpath_contains", "path": "$.data.roles", "expected": "qa"},
        ],
    )
    assert response.status_code == 200

    report_path = executor.evidence_writer.finalize()
    assert report_path.exists()

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["summary"]["total_steps"] == 2
    assert report["summary"]["failed_steps"] == 0

    evidence_files = list((outputs_dir / "evidence" / executor.evidence_writer.run_id).glob("*.json"))
    assert len(evidence_files) == 2
