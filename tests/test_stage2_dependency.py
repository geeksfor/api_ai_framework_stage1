from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage2.dependency_infer import DependencyInfer
from ai_api_framework.stage2.parser import SwaggerParser



def test_dependency_infer_links_create_to_followup() -> None:
    doc = json.loads(Path("swagger/examples/demo_openapi.json").read_text(encoding="utf-8"))
    index = SwaggerParser().parse(doc, source_file="swagger/examples/demo_openapi.json")

    deps = DependencyInfer().infer(index)
    create_item = next(item for item in deps if item["operation_id"] == "createOrder")
    related_ids = {x["operation_id"] for x in create_item["depends_on"]}
    assert "getOrderDetail" in related_ids or "listOrders" in related_ids
