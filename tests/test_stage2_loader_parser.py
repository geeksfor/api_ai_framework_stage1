from __future__ import annotations

from pathlib import Path

from ai_api_framework.stage2.loader import SwaggerLoader
from ai_api_framework.stage2.parser import SwaggerParser



def test_loader_and_parser_work(tmp_path: Path) -> None:
    raw_dir = tmp_path / "swagger_raw"
    loader = SwaggerLoader(raw_dir=str(raw_dir))
    document, saved_path = loader.load_local("swagger/examples/eservice_openapi.json")

    assert saved_path.exists()
    assert document["info"]["title"] == "eService"

    parser = SwaggerParser()
    index = parser.parse(document, source_file=str(saved_path))
    assert index.source_format == "openapi3"
    assert len(index.items) == 5
    operation_ids = {item.operation_id for item in index.items}
    assert {"loginUser", "createOrder", "listOrders", "getOrderDetail", "refundOrder"} <= operation_ids
