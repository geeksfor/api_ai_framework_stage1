from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ai_api_framework.core.client.models import HttpRequestData
from ai_api_framework.core.runner.api_executor import ApiExecutor
from ai_api_framework.stage3.models import ApiAuthConfig, ApiCase, ApiCaseExecutionResult
from ai_api_framework.stage3.registry import ApiRegistry, ApiRegistryItem


class ApiRunner:
    """
    Day11：单接口 Case 执行器。

    目标：
    1. 从 Stage2 的 api_index / api_inferred 里找到目标接口。
    2. 把 ApiCase 中的 request_overrides / extract / assertions 转成可执行请求。
    3. 复用第一阶段的 ApiExecutor，保持证据、断言、提取逻辑完全一致。
    """

    def __init__(self, executor: ApiExecutor, registry: ApiRegistry):
        self.executor = executor
        self.registry = registry

    def load_case(self, case_file: str | Path) -> ApiCase:
        payload = yaml.safe_load(Path(case_file).read_text(encoding="utf-8")) or {}
        return ApiCase.model_validate(payload)

    def run_case_file(self, case_file: str | Path) -> ApiCaseExecutionResult:
        case = self.load_case(case_file)
        return self.run_case(case)

    def run_case(
        self,
        case: ApiCase,
        *,
        step_name: Optional[str] = None,
        extra_overrides: Optional[Dict[str, Any]] = None,
    ) -> ApiCaseExecutionResult:
        item = self.registry.get(case.api_name)
        request_data = self._build_request_data(item=item, case=case, step_name=step_name, extra_overrides=extra_overrides)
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
            registry_meta={
                "operation_id": item.operation_id,
                "method": item.method,
                "path": item.path,
                "summary": item.summary,
                "tags": item.tags,
            },
        )

    def _build_request_data(
        self,
        *,
        item: ApiRegistryItem,
        case: ApiCase,
        step_name: Optional[str],
        extra_overrides: Optional[Dict[str, Any]],
    ) -> HttpRequestData:
        overrides = deepcopy(case.request_overrides)
        if extra_overrides:
            overrides = self._deep_merge(overrides, extra_overrides)

        headers = deepcopy(overrides.get("headers") or {})
        auth = case.auth
        if auth:
            self._apply_auth(headers, auth)

        raw_request = HttpRequestData(
            step_name=step_name or case.name or case.api_name,
            method=item.method,
            url=overrides.get("url") or item.path,
            headers=headers,
            params=deepcopy(overrides.get("params") or {}),
            json_body=deepcopy(overrides.get("json_body") or overrides.get("json") or None),
            data=deepcopy(overrides.get("data") or None),
            files=deepcopy(overrides.get("files") or None),
            timeout=overrides.get("timeout"),
        )
        rendered = HttpRequestData(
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
        return rendered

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
        if auth.actor:
            candidate_keys.extend(
                [
                    f"actors.{auth.actor}.token",
                    f"tokens.{auth.actor}",
                    f"{auth.actor}.token",
                ]
            )
        candidate_keys.extend(["token", "auth.token"])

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
