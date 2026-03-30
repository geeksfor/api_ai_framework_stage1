from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage2.parser import SwaggerParser
from ai_api_framework.stage2.swagger_infer import SwaggerInfer



def test_swagger_infer_outputs_review_records() -> None:
    doc = json.loads(Path("swagger/examples/demo_openapi.json").read_text(encoding="utf-8"))
    index = SwaggerParser().parse(doc, source_file="swagger/examples/demo_openapi.json")

    infer = SwaggerInfer()
    records = infer.infer(index)
    assert len(records) == len(index.items)

    login = next(item for item in records if item.operation_id == "loginUser")
    assert "登录" in login.semantics.purpose or "login" in login.semantics.purpose.lower()
    assert login.source.endswith("LlmClient")
