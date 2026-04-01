from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ai_api_framework.core.assertion.assertion_engine import AssertionEngineError
from ai_api_framework.core.client.models import HttpRequestData
from ai_api_framework.core.runner.api_executor import ApiExecutor
from ai_api_framework.stage3.models import ApiAuthConfig, ApiCase, ApiCaseExecutionResult
from ai_api_framework.stage3.registry import ApiRegistry, ApiRegistryItem


class ApiRunner:
    def __init__(self, executor: ApiExecutor, registry: ApiRegistry, request_interceptor: Any | None = None):
        self.executor = executor
        self.registry = registry
        self.request_interceptor = request_interceptor

    def load_case(self, case_file: str | Path) -> ApiCase:
        payload = yaml.safe_load(Path(case_file).read_text(encoding='utf-8')) or {}
        return ApiCase.model_validate(payload)

    def run_case_file(self, case_file: str | Path) -> ApiCaseExecutionResult:
        return self.run_case(self.load_case(case_file))

    def run_case(self, case: ApiCase, *, step_name: Optional[str] = None, extra_overrides: Optional[Dict[str, Any]] = None) -> ApiCaseExecutionResult:
        item = self.registry.get(case.api_name)
        request_data = self._build_request_data(item=item, case=case, step_name=step_name, extra_overrides=extra_overrides)
        if self.request_interceptor and self.request_interceptor.should_manage(case):
            return self._run_with_auth_management(case=case, item=item, request_data=request_data)
        response = self.executor.execute(
            step_name=request_data.step_name,
            request_data=request_data,
            assertions=case.assertions,
            extract_rules=case.extract,
            fail_on_assertion=case.fail_on_assertion,
        )
        extracted = self.executor.extractor.extract(response.body, case.extract) if case.extract else {}
        return ApiCaseExecutionResult(
            case_name=case.name or case.api_name,
            api_name=case.api_name,
            request_data=request_data,
            response_data=response,
            extracted=extracted,
            assertions=deepcopy(case.assertions),
            registry_meta=self._registry_meta(item),
        )

    def _run_with_auth_management(self, *, case: ApiCase, item: ApiRegistryItem, request_data: HttpRequestData) -> ApiCaseExecutionResult:
        prepared_request = self.request_interceptor.before_request(request_data, case, item)
        response = self.executor.client.send(prepared_request)
        if response.status_code in (401, 403) and self.request_interceptor.may_retry_on_auth_failure(case):
            replay_request = self.request_interceptor.on_auth_failure(prepared_request, case, response)
            if replay_request is not None:
                prepared_request = replay_request
                response = self.executor.client.send(prepared_request)
        assertion_results = self.executor.assertion_engine.evaluate(response, case.assertions) if case.assertions else []
        extracted: Dict[str, Any] = {}
        if case.extract:
            extracted = self.executor.extractor.extract(response.body, case.extract)
            self.executor.context.bulk_set(extracted)
        self.request_interceptor.finalize(case, prepared_request, response, assertion_results, extracted)
        self.executor.evidence_writer.write_step(
            step_name=prepared_request.step_name,
            request_data=prepared_request,
            response_data=response,
            assertion_results=[self._result_to_dict(x) for x in assertion_results],
            extracted=extracted,
            extra_meta={'context_snapshot': self.executor.context.snapshot(), 'auth_managed': True},
        )
        failed = [x for x in assertion_results if not x.success]
        if case.fail_on_assertion and failed:
            message = '\\n'.join([f'[{item.type}] {item.message}' for item in failed])
            raise AssertionEngineError(message)
        return ApiCaseExecutionResult(
            case_name=case.name or case.api_name,
            api_name=case.api_name,
            request_data=prepared_request,
            response_data=response,
            extracted=extracted,
            assertions=deepcopy(case.assertions),
            registry_meta=self._registry_meta(item),
        )

    def _build_request_data(self, *, item: ApiRegistryItem, case: ApiCase, step_name: Optional[str], extra_overrides: Optional[Dict[str, Any]]) -> HttpRequestData:
        overrides = deepcopy(case.request_overrides)
        if extra_overrides:
            overrides = self._deep_merge(overrides, extra_overrides)
        headers = deepcopy(overrides.get('headers') or {})
        auth = case.auth
        if auth and (not self.request_interceptor or not self.request_interceptor.should_manage(case)):
            self._apply_auth(headers, auth)
        raw_request = HttpRequestData(
            step_name=step_name or case.name or case.api_name,
            method=item.method,
            url=overrides.get('url') or item.path,
            headers=headers,
            params=deepcopy(overrides.get('params') or {}),
            json_body=deepcopy(overrides.get('json_body') or overrides.get('json') or None),
            data=deepcopy(overrides.get('data') or None),
            files=deepcopy(overrides.get('files') or None),
            timeout=overrides.get('timeout') or overrides.get('timeout_seconds'),
        )
        return HttpRequestData(
            step_name=raw_request.step_name,
            method=raw_request.method,
            url=self.executor.context.render(raw_request.url),
            headers=self.executor.context.render(raw_request.headers),
            params=self.executor.context.render(raw_request.params),
            json_body=self.executor.context.render(raw_request.json_body),
            data=self.executor.context.render(raw_request.data),
            files=raw_request.files,
            timeout=raw_request.timeout,
        )

    def _apply_auth(self, headers: Dict[str, Any], auth: ApiAuthConfig) -> None:
        if not auth.inject_bearer_token:
            return
        if headers.get(auth.header_name):
            return
        token = self._resolve_token(auth)
        if token:
            headers[auth.header_name] = auth.header_template.format(token=token)

    def _resolve_token(self, auth: ApiAuthConfig) -> Optional[str]:
        context = self.executor.context
        candidate_keys = []
        if auth.token_context_key:
            candidate_keys.append(auth.token_context_key)
        profile = auth.auth_profile or auth.actor
        if profile:
            candidate_keys.extend([f'actors.{profile}.token', f'tokens.{profile}', f'{profile}.token'])
        candidate_keys.extend(['token', 'auth.token'])
        for key in candidate_keys:
            try:
                value = context.get(key)
            except Exception:
                continue
            if value:
                return str(value)
        return None

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        merged = deepcopy(base)
        for key, value in override.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = ApiRunner._deep_merge(merged[key], value)
            else:
                merged[key] = deepcopy(value)
        return merged

    @staticmethod
    def _result_to_dict(result: Any) -> Dict[str, Any]:
        if hasattr(result, '__dict__'):
            return dict(result.__dict__)
        return dict(result)

    @staticmethod
    def _registry_meta(item: ApiRegistryItem) -> Dict[str, Any]:
        return {
            'operation_id': item.operation_id,
            'method': item.method,
            'path': item.path,
            'summary': item.summary,
            'tags': item.tags,
        }
