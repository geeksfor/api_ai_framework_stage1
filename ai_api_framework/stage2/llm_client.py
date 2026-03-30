from __future__ import annotations

import json
from typing import Any, Dict, Protocol

import httpx

from ai_api_framework.core.config.settings import LlmSettings
from ai_api_framework.stage2.review_models import InferredApiSemantics


class LlmClientError(RuntimeError):
    pass


class LlmClient(Protocol):
    def infer_api_semantics(self, payload: Dict[str, Any]) -> InferredApiSemantics:
        ...


class RuleBasedLlmClient:
    def infer_api_semantics(self, payload: Dict[str, Any]) -> InferredApiSemantics:
        api = payload["api"]
        rules = payload.get("rule_summary", {})
        action = rules.get("action", api.get("method", "request"))
        key_fields = list(rules.get("key_fields", []))[:8]
        field_hints = list(rules.get("field_hints", []))[:6]
        risks = list(rules.get("risk_flags", []))[:6]

        purpose = self._build_purpose(api, action)
        preconditions = self._build_preconditions(api, action, rules)
        assertions = self._build_assertions(api, action, key_fields)
        if field_hints:
            assertions.append(f"关注字段语义: {', '.join(field_hints[:3])}")

        confidence = 0.88
        if not api.get("summary") and not key_fields:
            confidence = 0.62

        return InferredApiSemantics(
            purpose=purpose,
            key_fields=key_fields,
            preconditions=preconditions,
            assertions=assertions,
            risks=risks,
            confidence=confidence,
        )
    def _build_purpose(self, api: Dict[str, Any], action: str) -> str:
        summary = api.get("summary") or api.get("operation_id") or api.get("path")
        mapping = {
            "login": "用于登录并获取鉴权凭证",
            "create": "用于创建业务对象并返回结果",
            "update": "用于更新业务对象并验证变更生效",
            "delete": "用于删除业务对象或将其置为失效",
            "query": "用于查询列表、分页结果或筛选结果集",
            "detail": "用于查询单个对象详情",
            "approve": "用于执行审批通过并推进状态流转",
            "reject": "用于执行驳回并校验驳回原因与状态变化",
            "assign": "用于分配角色、归属关系或授权对象",
            "bind": "用于建立对象之间的绑定关系",
            "unbind": "用于解除对象之间的绑定关系",
            "import": "用于导入文件或批量写入业务数据",
            "export": "用于导出筛选结果或报表数据",
            "verify": "用于校验 token、signature 或业务合法性",
            "parse": "用于解析 token 或识别其中的业务信息",
            "statistics": "用于统计汇总业务数据或报表指标",
            "consent": "用于提交或查询承知/确认状态",
        }
        base = mapping.get(action, "用于完成一次接口调用")
        return f"{base}；接口描述：{summary}"

    def _build_preconditions(self, api: Dict[str, Any], action: str, rules: Dict[str, Any]) -> list[str]:
        items: list[str] = []
        if rules.get("auth_required"):
            items.append("需要先完成登录或准备有效 token/cookie/signature")
        if action in {"update", "delete", "detail", "approve", "reject", "assign", "bind", "unbind"}:
            items.append("通常需要前置创建数据、查询到目标记录，或先拿到对象 id")
        if action in {"verify", "parse"}:
            items.append("需要准备合法或非法的 token、signature、nonce 等测试输入")
        if action in {"import", "export"}:
            items.append("通常需要准备导入文件、导出筛选条件或模板文件")
        if api.get("request_body"):
            items.append("请求体必填字段需要构造完整且类型匹配")
        if not items:
            items.append("确保请求参数满足最小输入条件")
        return items

    def _build_assertions(self, api: Dict[str, Any], action: str, key_fields: list[str]) -> list[str]:
        items = ["断言 HTTP 状态码与业务 code"]
        if key_fields:
            items.append(f"断言关键字段存在且类型正确: {', '.join(key_fields[:4])}")
        if action in {"create", "update", "delete", "approve", "reject", "assign", "bind", "unbind", "import"}:
            items.append("必要时串联查询或详情接口确认状态、关系或数据变化")
        if action in {"export"}:
            items.append("断言导出任务、导出结果或下载结果符合预期")
        if action in {"verify", "parse"}:
            items.append("断言 token/signature/nonce 的校验结果与预期一致")
        if action in {"statistics", "query"}:
            items.append("断言筛选条件、分页结果、统计字段或返回数量符合预期")
        return items


class OpenAICompatibleLlmClient:
    def __init__(self, settings: LlmSettings):
        if not settings.base_url:
            raise LlmClientError("LLM_BASE_URL is required for openai_compatible provider")
        self.settings = settings

    def infer_api_semantics(self, payload: Dict[str, Any]) -> InferredApiSemantics:
        prompt = self._build_prompt(payload)
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"

        body = {
            "model": self.settings.model,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an API semantic analyzer. Output JSON only with keys: "
                        "purpose,key_fields,preconditions,assertions,risks,confidence"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }

        with httpx.Client(timeout=self.settings.timeout) as client:
            response = client.post(self.settings.base_url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LlmClientError(f"llm response is not valid JSON: {content}") from exc
        return InferredApiSemantics.model_validate(parsed)

    @staticmethod
    def _build_prompt(payload: Dict[str, Any]) -> str:
        return json.dumps(payload, ensure_ascii=False, indent=2)


class LlmClientFactory:
    @staticmethod
    def create(settings: LlmSettings) -> LlmClient:
        provider = settings.provider.strip().lower()
        if provider in {"rule_based", "mock", "offline"}:
            return RuleBasedLlmClient()
        if provider in {"openai_compatible", "openai-compatible"}:
            return OpenAICompatibleLlmClient(settings)
        raise LlmClientError(f"unsupported llm provider: {settings.provider}")
