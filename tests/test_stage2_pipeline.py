from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.core.config.settings import load_settings
from ai_api_framework.stage2.pipeline import Stage2Pipeline



def test_stage2_pipeline_generates_assets(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SWAGGER_RAW_DIR", str(tmp_path / "swagger_raw"))
    monkeypatch.setenv("SWAGGER_GENERATED_DIR", str(tmp_path / "swagger_generated"))
    monkeypatch.setenv("OUTPUTS_DIR", str(tmp_path / "outputs"))
    settings = load_settings(app_env="test")

    result = Stage2Pipeline(settings).run("swagger/examples/demo_openapi.json")
    for key in ["raw", "api_index", "api_enriched", "api_inferred"]:
        assert Path(result[key]).exists(), key

    index_data = json.loads(Path(result["api_index"]).read_text(encoding="utf-8"))
    assert index_data["source_format"] == "openapi3"

    inferred_data = json.loads(Path(result["api_inferred"]).read_text(encoding="utf-8"))
    assert any(item["operation_id"] == "refundOrder" for item in inferred_data)
