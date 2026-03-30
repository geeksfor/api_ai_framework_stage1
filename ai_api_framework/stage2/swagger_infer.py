from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_api_framework.core.config.settings import LlmSettings
from ai_api_framework.stage2.dependency_infer import DependencyInfer
from ai_api_framework.stage2.field_infer_rules import FieldInferRules
from ai_api_framework.stage2.llm_client import LlmClient, LlmClientFactory
from ai_api_framework.stage2.review_models import ReviewedInferenceRecord
from ai_api_framework.stage2.spec_models import ApiIndex, ApiSpec


class SwaggerInfer:
    def __init__(self, llm_client: Optional[LlmClient] = None, llm_settings: Optional[LlmSettings] = None):
        self.field_rules = FieldInferRules()
        self.dependency_infer = DependencyInfer()
        self.llm_client = llm_client or LlmClientFactory.create(llm_settings or LlmSettings())

    def build_rule_enriched(self, index: ApiIndex) -> List[Dict[str, Any]]:
        dependencies_by_operation = {
            item["operation_id"]: item.get("depends_on", []) for item in self.dependency_infer.infer(index)
        }
        results: List[Dict[str, Any]] = []
        for api in index.items:
            rule_summary = self.field_rules.infer(api)
            rule_summary["dependencies"] = dependencies_by_operation.get(api.operation_id, [])
            results.append(
                {
                    "path": api.path,
                    "method": api.method,
                    "operation_id": api.operation_id,
                    "summary": api.summary,
                    "tags": api.tags,
                    "rule_summary": rule_summary,
                }
            )
        return results

    def infer(self, index: ApiIndex) -> List[ReviewedInferenceRecord]:
        dependencies_by_operation = {
            item["operation_id"]: item.get("depends_on", []) for item in self.dependency_infer.infer(index)
        }
        records: List[ReviewedInferenceRecord] = []
        for api in index.items:
            rule_summary = self.field_rules.infer(api)
            rule_summary["dependencies"] = dependencies_by_operation.get(api.operation_id, [])
            payload = {
                "api": api.model_dump(mode="json", by_alias=True),
                "rule_summary": rule_summary,
            }
            semantics = self.llm_client.infer_api_semantics(payload)
            needs_manual_review = semantics.confidence < 0.75 or not api.summary
            record = ReviewedInferenceRecord(
                path=api.path,
                method=api.method,
                operation_id=api.operation_id,
                source=self.llm_client.__class__.__name__,
                confidence=semantics.confidence,
                review_status="pending",
                needs_manual_review=needs_manual_review,
                review_comment="需要人工确认 AI 输出是否与真实业务一致" if needs_manual_review else "",
                rule_summary=rule_summary,
                semantics=semantics,
            )
            records.append(record)
        return records

    def dump_records(self, records: List[ReviewedInferenceRecord], output_path: str) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        import json
        path.write_text(
            json.dumps([record.model_dump(mode="json") for record in records], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path
