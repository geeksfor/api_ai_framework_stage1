from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData
from ai_api_framework.core.utils.serialization import make_json_safe, safe_json_dumps


class EvidenceWriter:
    def __init__(self, outputs_dir: str = "outputs"):
        self.outputs_dir = Path(outputs_dir)
        self.evidence_dir = self.outputs_dir / "evidence"
        self.reports_dir = self.outputs_dir / "reports"
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.run_dir = self.evidence_dir / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.step_records: List[Dict[str, Any]] = []
        self.flow_step_records: List[Dict[str, Any]] = []

    def write_step(
        self,
        step_name: str,
        request_data: HttpRequestData,
        response_data: HttpResponseData,
        assertion_results: List[Dict[str, Any]],
        extracted: Dict[str, Any],
        extra_meta: Optional[Dict[str, Any]] = None,
    ) -> Path:
        payload = {
            "run_id": self.run_id,
            "step_name": step_name,
            "timestamp": datetime.now().isoformat(),
            "request": {
                "method": request_data.method,
                "url": request_data.url,
                "headers": make_json_safe(request_data.headers),
                "params": make_json_safe(request_data.params),
                "json": make_json_safe(request_data.json_body),
                "data": make_json_safe(request_data.data),
            },
            "response": {
                "status_code": response_data.status_code,
                "headers": make_json_safe(response_data.headers),
                "body": make_json_safe(response_data.body),
                "text": response_data.text,
                "elapsed_ms": response_data.elapsed_ms,
                "request_id": response_data.request_id,
                "trace_id": response_data.trace_id,
            },
            "assertions": make_json_safe(assertion_results),
            "extracted": make_json_safe(extracted),
            "extra_meta": make_json_safe(extra_meta or {}),
        }

        file_path = self.run_dir / f"{step_name}.json"
        file_path.write_text(safe_json_dumps(payload), encoding="utf-8")
        self.step_records.append(payload)

        self._attach_allure(f"{step_name}_request", payload["request"])
        self._attach_allure(f"{step_name}_response", payload["response"])
        self._attach_allure(f"{step_name}_assertions", payload["assertions"])
        return file_path

    def write_flow_step(self, flow_name: str, step_name: str, payload: Dict[str, Any]) -> Path:
        record = {
            "run_id": self.run_id,
            "record_type": "flow_step",
            "flow_name": flow_name,
            "step_name": step_name,
            "timestamp": datetime.now().isoformat(),
            **make_json_safe(payload),
        }
        file_path = self.run_dir / f"flow__{flow_name}__{step_name}.json"
        file_path.write_text(safe_json_dumps(record), encoding="utf-8")
        self.flow_step_records.append(record)
        self._attach_allure(f"flow_step_{flow_name}_{step_name}", record)
        return file_path

    def finalize(self, summary_extra: Optional[Dict[str, Any]] = None) -> Path:
        report = {
            "run_id": self.run_id,
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_steps": len(self.step_records),
                "failed_steps": sum(
                    1 for step in self.step_records if not all(item.get("success") for item in step["assertions"])
                ),
                "total_flow_steps": len(self.flow_step_records),
                "failed_flow_steps": sum(1 for step in self.flow_step_records if step.get("status") == "failed"),
            },
            "steps": self.step_records,
            "flow_steps": self.flow_step_records,
            "extra": make_json_safe(summary_extra or {}),
        }
        report_path = self.reports_dir / "execution_report.json"
        report_path.write_text(safe_json_dumps(report), encoding="utf-8")
        self._attach_allure("execution_report", report)
        return report_path

    def _attach_allure(self, name: str, content: Any) -> None:
        try:
            import allure

            allure.attach(
                safe_json_dumps(content),
                name=name,
                attachment_type=allure.attachment_type.JSON,
            )
        except Exception:
            return
