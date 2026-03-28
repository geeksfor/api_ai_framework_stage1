from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Optional

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine, AssertionResult
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor


class ApiExecutor:
    def __init__(
        self,
        client: HttpClient,
        context: ContextManager,
        assertion_engine: AssertionEngine,
        extractor: Extractor,
        evidence_writer: EvidenceWriter,
    ):
        self.client = client
        self.context = context
        self.assertion_engine = assertion_engine
        self.extractor = extractor
        self.evidence_writer = evidence_writer

    def execute(
        self,
        step_name: str,
        request_data: HttpRequestData,
        assertions: Optional[List[Dict[str, Any]]] = None,
        extract_rules: Optional[Dict[str, Any]] = None,
        fail_on_assertion: bool = True,
    ) -> HttpResponseData:
        rendered_request = HttpRequestData(
            step_name=step_name,
            method=request_data.method,
            url=self.context.render(request_data.url),
            headers=self.context.render(request_data.headers),
            params=self.context.render(request_data.params),
            json_body=self.context.render(request_data.json_body),
            data=self.context.render(request_data.data),
            files=request_data.files,
            timeout=request_data.timeout,
        )

        response = self.client.send(rendered_request)

        assertion_results: List[AssertionResult] = []
        if assertions:
            if fail_on_assertion:
                assertion_results = self.assertion_engine.assert_all(response, assertions)
            else:
                assertion_results = self.assertion_engine.evaluate(response, assertions)

        extracted: Dict[str, Any] = {}
        if extract_rules:
            extracted = self.extractor.extract(response.body, extract_rules)
            self.context.bulk_set(extracted)

        self.evidence_writer.write_step(
            step_name=step_name,
            request_data=rendered_request,
            response_data=response,
            assertion_results=[asdict(item) for item in assertion_results],
            extracted=extracted,
            extra_meta={"context_snapshot": self.context.snapshot()},
        )
        return response
