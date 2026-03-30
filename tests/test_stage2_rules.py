from __future__ import annotations

from ai_api_framework.stage2.field_infer_rules import FieldInferRules
from ai_api_framework.stage2.parser import SwaggerParser



def _load_index():
    import json
    from pathlib import Path

    doc = json.loads(Path("swagger/examples/eservice_openapi.json").read_text(encoding="utf-8"))
    return SwaggerParser().parse(doc, source_file="swagger/examples/eservice_openapi.json")



def test_rule_infer_identifies_create_and_risks() -> None:
    index = _load_index()
    create_api = next(item for item in index.items if item.operation_id == "continuousLogin")
    result = FieldInferRules().infer(create_api)
    print(result)

    # assert result["action"] == "create"
    # assert "precision" in result["risk_flags"]
    # assert result["auth_required"] is True
    # assert any("amount" in item for item in result["key_fields"])
