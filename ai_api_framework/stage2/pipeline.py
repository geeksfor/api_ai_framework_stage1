'''
加载 swagger
解析 swagger
生成 api_index.json
生成 api_enriched.json
生成 api_inferred.json
'''
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from ai_api_framework.core.config.settings import AppSettings
from ai_api_framework.stage2.loader import SwaggerLoader
from ai_api_framework.stage2.parser import SwaggerParser
from ai_api_framework.stage2.swagger_infer import SwaggerInfer


class Stage2Pipeline:
    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.loader = SwaggerLoader(
            raw_dir=settings.swagger.raw_dir,
            verify_ssl=settings.swagger.verify_ssl,
            timeout=settings.http.timeout,
        )
        self.parser = SwaggerParser()
        self.infer = SwaggerInfer(llm_settings=settings.llm)

    def run(self, source: str, force_refresh: bool = False) -> Dict[str, str]:
        document, raw_path = self.loader.load(source, force_refresh=force_refresh)
        generated_dir = Path(self.settings.swagger.generated_dir)
        generated_dir.mkdir(parents=True, exist_ok=True)

        index = self.parser.parse(document, source_file=str(raw_path))
        api_index_path = self.parser.dump_index(index, str(generated_dir / "api_index.json"))

        enriched = self.infer.build_rule_enriched(index)
        enriched_path = generated_dir / "api_enriched.json"
        enriched_path.write_text(__import__("json").dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8")

        inferred = self.infer.infer(index)
        inferred_path = self.infer.dump_records(inferred, str(generated_dir / "api_inferred.json"))

        return {
            "raw": str(raw_path),
            "api_index": str(api_index_path),
            "api_enriched": str(enriched_path),
            "api_inferred": str(inferred_path),
        }
