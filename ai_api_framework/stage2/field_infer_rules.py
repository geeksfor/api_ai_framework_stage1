from __future__ import annotations

"""
管理后台 / 集成平台场景的规则推断器（项目定制版）。

适配特征：
1. 适合 eService / 罗e联 ELink / 智慧看板 / PC 管理端 / OpenAPI / 消息中心 / 审批模块；
2. 同时兼容英文 operationId 和中文 summary；
3. 对“POST 查询”“POST 校验”“POST 解析”“POST 导出”等非纯 REST 风格接口更友好；
4. 支持可选 schema_registry，用于解析 OpenAPI $ref，避免字段抽取不完整。

返回结构尽量保持稳定，便于 swagger_infer / case_generator / flow_generator 直接消费。
"""

from collections import Counter
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .spec_models import ApiSpec
except Exception:  # pragma: no cover
    ApiSpec = Any  # type: ignore


class FieldInferRules:
    """
    基于 path / method / operationId / summary / tags / schema 字段名的可解释规则推断器。
    目标不是绝对“理解业务”，而是为 AI 语义补全和用例生成提供稳定先验。
    """

    # ------------------------------------------------------------------
    # 项目专属动作词表
    # ------------------------------------------------------------------
    DEFAULT_ACTION_KEYWORDS: Dict[str, List[str]] = {
        "login": [
            "login", "signin", "sso", "logout", "登录", "登陆", "登录接口",
            "获取token", "获取登录信息"
        ],
        "create": [
            "create", "add", "save", "insert", "generate", "new", "新增",
            "创建", "添加", "保存", "生成", "新建", "submit", "提交"
        ],
        "update": [
            "update", "edit", "modify", "change", "patch", "sort", "order",
            "更新", "修改", "编辑", "变更", "拖动排序", "排序"
        ],
        "delete": [
            "delete", "remove", "clear", "删除", "移除", "清除"
        ],
        "query": [
            "query", "search", "list", "page", "pages", "select", "get",
            "options", "option", "count", "find", "filter",
            "获取", "查询", "列表", "分页", "下拉", "未读", "获取所有",
            "获取用户信息", "获取医院", "获取仪器"
        ],
        "detail": [
            "detail", "info", "profile", "single", "one", "getbyid",
            "详情", "明细", "单个", "根据id获取", "根据申请id获取", "模版详情"
        ],
        "approve": [
            "approve", "audit", "review", "agree", "auto", "pass",
            "审批", "审核", "同意", "通过", "自动审批"
        ],
        "reject": [
            "reject", "refuse", "deny", "拒绝", "驳回"
        ],
        "assign": [
            "assign", "grant", "authorize", "授权", "分配", "角色分配",
            "assignuserroles"
        ],
        "bind": [
            "bind", "link", "attach", "绑定"
        ],
        "unbind": [
            "unbind", "unlink", "detach", "解绑", "未绑定"
        ],
        "import": [
            "import", "upload", "导入", "上传", "excel"
        ],
        "export": [
            "export", "download", "导出", "下载"
        ],
        "verify": [
            "verify", "check", "valid", "validate", "校验", "检查", "是否有效"
        ],
        "parse": [
            "parse", "decode", "解析"
        ],
        "statistics": [
            "statistics", "stat", "统计"
        ],
        "consent": [
            "consent", "承知", "签署承知"
        ],
    }

    # ------------------------------------------------------------------
    # 字段语义标签（项目定制版）
    # ------------------------------------------------------------------
    FIELD_HINT_PATTERNS: Dict[str, Sequence[str]] = {
        "identity": [
            "id", "uid", "userid", "instrumentid", "templateid", "reminderid",
            "maintenancegroupid", "groupid", "categoryid", "instrumentcategoryid",
            "associationid", "deviceid", "customerid", "fileid", "openid",
            "referrerid", "requestid", "incidentid"
        ],
        "biz_code": [
            "code", "customercode", "productcode", "hospitalcode",
            "instrumentcode", "rolecode", "channel", "datakey", "newdatakey"
        ],
        "display": [
            "name", "title", "description", "detail", "detailstring", "message",
            "content", "link", "keyword", "customername", "productname",
            "hospitalname", "rolename", "label", "alias"
        ],
        "status": [
            "status", "deleted", "hasfinished", "subscribe", "state", "phase",
            "enabled", "disabled", "active", "type", "eventtype", "hasdata",
            "hasconsent"
        ],
        "auth": [
            "token", "signature", "nonce", "clientid", "authorization",
            "secret", "password", "ticket", "code"
        ],
        "operator": [
            "createdby", "updatedby", "createby", "updateby", "receiver",
            "receivers", "ciamid", "ciamuid", "wechatuid", "owner", "reviewer",
            "approver", "username", "firstname", "lastname", "mobile",
            "phonenumber", "email"
        ],
        "time": [
            "time", "date", "createdtime", "updatedtime", "createtime",
            "updatetime", "starttime", "endtime", "startdate", "enddate",
            "repeatendtime", "messagetime", "deadline"
        ],
        "pagination": [
            "pageno", "pagesize", "current", "pages", "total", "limit",
            "offset", "cursor"
        ],
        "permission": [
            "role", "roles", "permission", "scope", "resource", "category",
            "productcode", "department", "departmentname", "hospitalcode",
            "customercode"
        ],
        "file": [
            "file", "url", "path", "attachment", "image", "avatar", "icon",
            "oss"
        ],
        "audit": [
            "remark", "reason", "comment", "approve", "reject", "audit",
            "review"
        ],
        "list_like": [
            "list", "items", "data", "payload", "roles", "receivers",
            "customerids", "customercodes", "instruments", "records"
        ],
    }

    DOMAIN_KEYWORDS: Sequence[str] = (
        "admin", "pc", "message", "openapi", "auth", "approve", "elink",
        "digital", "slate", "report", "banner", "instrument", "customer",
        "template", "reminder", "qrcode", "consent", "config", "internal",
        "home", "wxwork", "wechat", "sso"
    )

    ACTION_RISK_FLAGS: Dict[str, List[str]] = {
        "login": [
            "auth", "session_expiry", "invalid_credentials", "token_contract"
        ],
        "create": [
            "required_fields", "duplicate_submission", "uniqueness", "idempotency"
        ],
        "update": [
            "permission", "stale_data", "idempotency", "audit_trail"
        ],
        "delete": [
            "permission", "soft_delete_visibility", "referential_integrity", "audit_trail"
        ],
        "query": [
            "data_scope", "pagination_boundary", "filter_combination_validation",
            "sensitive_fields_masking"
        ],
        "detail": [
            "data_scope", "sensitive_fields_masking", "id_reference_validation"
        ],
        "approve": [
            "permission", "status_transition", "idempotency", "audit_trail"
        ],
        "reject": [
            "permission", "status_transition", "required_reason", "audit_trail"
        ],
        "assign": [
            "permission", "role_scope_consistency", "duplicate_binding",
            "batch_partial_success"
        ],
        "bind": [
            "permission", "relation_consistency", "duplicate_binding"
        ],
        "unbind": [
            "permission", "relation_consistency", "orphan_data_check"
        ],
        "import": [
            "file_type_validation", "file_size_limit", "template_validation",
            "partial_success"
        ],
        "export": [
            "data_scope", "record_limit", "sensitive_fields_masking"
        ],
        "verify": [
            "signature_validation", "nonce_replay", "token_expiry",
            "client_binding_validation"
        ],
        "parse": [
            "token_integrity", "expired_token_handling", "invalid_token_error_contract"
        ],
        "statistics": [
            "filter_validation", "date_range_boundary", "data_scope"
        ],
        "consent": [
            "status_transition", "repeat_submit", "idempotency", "audit_trail"
        ],
    }

    # 常见包装字段 / 噪音字段，避免干扰关键字段提取
    IGNORED_FIELD_NAMES = {
        "code", "payload", "errormessage",
        "config", "raw", "empty",
        "keycomparator", "ignoreerror", "ignorecase", "dateformat",
        "ignorenullvalue", "transientsupport", "striptrailingzeros",
        "checkduplicate",
    }

    # 判定为“公开或集成校验类”的路径关键词：不强制判定为 session auth
    PUBLIC_PATH_KEYWORDS: Sequence[str] = (
        "/openapi/",
        "/auth/login",
        "/auth/verify",
        "/wxwork/login",
        "/wechat/ticket",
        "/qrcode/check",
        "/verify/qrcode",
        "/sso/login",
        "/mock/",
        "/login",
    )

    def __init__(
        self,
        action_keywords: Optional[Dict[str, Sequence[str]]] = None,
        field_hint_patterns: Optional[Dict[str, Sequence[str]]] = None,
        schema_registry: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.action_keywords: Dict[str, Tuple[str, ...]] = {
            action: tuple(self._normalize_token(v) for v in values)
            for action, values in (action_keywords or self.DEFAULT_ACTION_KEYWORDS).items()
        }
        self.field_hint_patterns: Dict[str, Tuple[str, ...]] = {
            hint: tuple(self._normalize_token(v) for v in values)
            for hint, values in (field_hint_patterns or self.FIELD_HINT_PATTERNS).items()
        }
        self.schema_registry = schema_registry or {}

    def infer(self, api: ApiSpec) -> Dict[str, Any]:
        """
        对单个接口做规则推断。

        返回结构：
        {
          "domain": "admin_backend",
          "action": "approve",
          "action_score": 0.91,
          "action_keywords": ["approve", "审批"],
          "field_hints": {"status": ["status"], "identity": ["id"]},
          "key_fields": ["id", "status", "customerCode", "pageNo"],
          "auth_required": True,
          "risk_flags": [...],
          "resource_tokens": [...],
          "rule_summary": "..."
        }
        """
        text_bag = self._build_text_bag(api)
        action, action_score, matched_keywords = self._infer_action(api, text_bag)
        field_hints = self._infer_field_hints(api)
        key_fields = self._infer_key_fields(field_hints)
        auth_required = self._infer_auth_required(api, action)
        resource_tokens = self._extract_resource_tokens(api)
        risk_flags = self._infer_risk_flags(action, field_hints, auth_required)

        result = {
            "domain": "admin_backend",
            "action": action,
            "action_score": action_score,
            "action_keywords": matched_keywords,
            "field_hints": field_hints,
            "key_fields": key_fields,
            "auth_required": auth_required,
            "risk_flags": risk_flags,
            "resource_tokens": resource_tokens,
        }
        result["rule_summary"] = self._build_rule_summary(api, result)
        return result

    def infer_many(self, items: Iterable[ApiSpec]) -> List[Dict[str, Any]]:
        return [self.infer(item) for item in items]

    # ------------------------------------------------------------------
    # 动作推断
    # ------------------------------------------------------------------
    def _infer_action(self, api: ApiSpec, text_bag: str) -> Tuple[str, float, List[str]]:
        scores: Counter[str] = Counter()
        matched: Dict[str, List[str]] = {}

        path_raw = self._get_str(api, "path")
        operation_id_raw = self._get_str(api, "operation_id") or self._get_str(api, "operationId")
        summary_raw = self._get_str(api, "summary")
        tags_text = " ".join(str(tag) for tag in self._get_attr(api, "tags", []))

        path = self._normalize_token(path_raw)
        operation_id = self._normalize_token(operation_id_raw)
        summary = self._normalize_token(summary_raw)
        tags = self._normalize_token(tags_text)
        method = self._get_str(api, "method").lower()

        for action, keywords in self.action_keywords.items():
            for keyword in keywords:
                if not keyword:
                    continue
                hit = False
                weight = 0
                if keyword in path:
                    hit = True
                    weight += 3
                if keyword in operation_id:
                    hit = True
                    weight += 3
                if keyword in summary:
                    hit = True
                    weight += 2
                if keyword in tags:
                    hit = True
                    weight += 1
                if not hit and keyword in text_bag:
                    hit = True
                    weight += 1
                if hit:
                    scores[action] += weight
                    matched.setdefault(action, []).append(keyword)

        # HTTP 方法基础偏置：注意该项目存在大量“POST 查询 / POST 校验 / POST 导出”
        if method == "post":
            scores["create"] += 1
            if any(token in path for token in (
                "list", "page", "query", "search", "statistics", "count",
                "verify", "parse", "export", "login", "consent"
            )):
                scores["create"] -= 1
        elif method == "put":
            scores["update"] += 2
        elif method == "patch":
            scores["update"] += 2
        elif method == "delete":
            scores["delete"] += 3
        elif method == "get":
            scores["query"] += 1
            if re.search(r"/\{[^/]+\}$", path_raw):
                scores["detail"] += 2

        # path / summary 强规则
        if any(token in path for token in ("list", "page", "query", "search", "option", "options", "count")):
            scores["query"] += 3
        if any(token in summary for token in ("获取", "查询", "列表", "分页", "下拉", "未读")):
            scores["query"] += 2

        if any(token in path for token in ("detail", "info")) or re.search(r"/\{[^/]+\}$", path_raw):
            scores["detail"] += 2
        if any(token in summary for token in ("详情", "明细", "单个", "根据id获取")):
            scores["detail"] += 2

        if any(token in path for token in ("approve", "audit", "agree", "auto")):
            scores["approve"] += 4
        if any(token in summary for token in ("审批", "审核", "同意", "通过")):
            scores["approve"] += 3

        if any(token in path for token in ("reject", "refuse", "deny")):
            scores["reject"] += 4
        if any(token in summary for token in ("拒绝", "驳回")):
            scores["reject"] += 3

        if any(token in path for token in ("import", "upload")):
            scores["import"] += 4
        if any(token in summary for token in ("导入", "上传", "excel")):
            scores["import"] += 3

        if any(token in path for token in ("export", "download")):
            scores["export"] += 4
        if "导出" in summary:
            scores["export"] += 3

        if any(token in path for token in ("verify", "check", "valid")):
            scores["verify"] += 4
        if any(token in summary for token in ("校验", "检查", "是否有效")):
            scores["verify"] += 3

        if any(token in path for token in ("parse", "decode")):
            scores["parse"] += 4
        if "解析" in summary:
            scores["parse"] += 3

        if "statistics" in path or "统计" in summary:
            scores["statistics"] += 4

        if any(token in path for token in ("assign", "roles")):
            scores["assign"] += 3
        if any(token in summary for token in ("授权", "分配角色", "角色")):
            scores["assign"] += 2

        if "unbind" in path or "解绑" in summary or "未绑定" in summary:
            scores["unbind"] += 3
        if "bind" in path or "绑定" in summary:
            scores["bind"] += 2

        if "consent" in path or "承知" in summary:
            scores["consent"] += 4

        if "login" in path or "登录" in summary:
            scores["login"] += 4

        if not scores:
            default_action = "query" if method == "get" else "create"
            return default_action, 0.35, []

        action, best_score = scores.most_common(1)[0]
        total = sum(scores.values()) or 1
        confidence = round(min(0.97, best_score / total + 0.35), 2)
        return action, confidence, sorted(set(matched.get(action, [])))

    # ------------------------------------------------------------------
    # 字段推断
    # ------------------------------------------------------------------
    def _infer_field_hints(self, api: ApiSpec) -> Dict[str, List[str]]:
        field_names = self._collect_field_names(api)
        hint_map: Dict[str, List[str]] = {hint: [] for hint in self.field_hint_patterns}

        for field_name in field_names:
            token = self._normalize_token(field_name).replace(" ", "").replace("_", "")
            for hint, patterns in self.field_hint_patterns.items():
                if any(pattern and pattern.replace(" ", "").replace("_", "") in token for pattern in patterns):
                    hint_map[hint].append(field_name)

        return {hint: sorted(set(values)) for hint, values in hint_map.items() if values}

    def _infer_key_fields(self, field_hints: Dict[str, List[str]]) -> List[str]:
        priority = [
            "identity", "biz_code", "status", "permission", "audit",
            "time", "auth", "operator", "display"
        ]
        key_fields: List[str] = []
        for hint in priority:
            key_fields.extend(field_hints.get(hint, []))

        if len(key_fields) < 6:
            for hint in ("pagination", "file", "list_like"):
                key_fields.extend(field_hints.get(hint, []))

        deduped: List[str] = []
        seen = set()
        for field in key_fields:
            if field not in seen:
                seen.add(field)
                deduped.append(field)
        return deduped[:10]

    def _infer_auth_required(self, api: ApiSpec, action: str) -> bool:
        security = self._get_attr(api, "security", None)
        if security:
            return True

        header_params = [
            p for p in self._get_attr(api, "parameters", [])
            if (self._get_str(p, "location") or self._get_str(p, "in")) == "header"
        ]
        header_names = [
            self._normalize_token(self._get_str(p, "name")).replace(" ", "")
            for p in header_params
        ]
        if any(name in ("authorization", "token", "accesstoken", "xaccesskey") for name in header_names):
            return True

        path = self._get_str(api, "path")
        normalized_path = self._normalize_token(path)

        if any(keyword in path for keyword in self.PUBLIC_PATH_KEYWORDS):
            return False

        public_keywords = (
            "login", "signin", "captcha", "public", "health", "ping",
            "verify token", "parse token", "create token"
        )
        if action in {"login", "verify", "parse"}:
            return False
        if any(keyword in normalized_path for keyword in public_keywords):
            return False

        return True

    def _infer_risk_flags(
        self,
        action: str,
        field_hints: Dict[str, List[str]],
        auth_required: bool,
    ) -> List[str]:
        risk_flags = list(self.ACTION_RISK_FLAGS.get(action, []))

        if auth_required:
            risk_flags.append("permission")
        if "permission" in field_hints:
            risk_flags.extend(["data_scope", "role_scope_consistency"])
        if "status" in field_hints:
            risk_flags.append("status_transition")
        if "identity" in field_hints:
            risk_flags.append("id_reference_validation")
        if "biz_code" in field_hints:
            risk_flags.append("biz_code_validation")
        if "file" in field_hints:
            risk_flags.extend(["file_type_validation", "file_size_limit"])
        if "pagination" in field_hints:
            risk_flags.append("pagination_boundary")
        if "auth" in field_hints:
            risk_flags.extend(["sensitive_field_masking", "secret_leakage", "signature_validation"])
        if "list_like" in field_hints:
            risk_flags.append("batch_partial_success")

        return sorted(set(risk_flags))

    def _build_rule_summary(self, api: ApiSpec, result: Dict[str, Any]) -> str:
        operation_id = self._get_str(api, "operation_id") or self._get_str(api, "operationId") or "<no-operation-id>"
        path = self._get_str(api, "path")
        method = self._get_str(api, "method").upper()
        key_fields = ", ".join(result.get("key_fields", [])[:6]) or "none"
        risks = ", ".join(result.get("risk_flags", [])[:6]) or "none"
        resources = ", ".join(result.get("resource_tokens", [])[:5]) or "generic"
        auth_text = "requires auth" if result.get("auth_required") else "public/no-session-auth"
        return (
            f"{method} {path} ({operation_id}) inferred as action={result.get('action')} "
            f"in admin_backend domain, resources={resources}, key_fields={key_fields}, "
            f"{auth_text}, risks={risks}."
        )

    # ------------------------------------------------------------------
    # 字段收集与文本处理
    # ------------------------------------------------------------------
    def _build_text_bag(self, api: ApiSpec) -> str:
        parts = [
            self._get_str(api, "path"),
            self._get_str(api, "method"),
            self._get_str(api, "operation_id") or self._get_str(api, "operationId"),
            self._get_str(api, "summary"),
            self._get_str(api, "description"),
            " ".join(str(tag) for tag in self._get_attr(api, "tags", [])),
        ]
        return self._normalize_token(" ".join(filter(None, parts)))

    def _collect_field_names(self, api: ApiSpec) -> List[str]:
        names: List[str] = []

        for param in self._get_attr(api, "parameters", []):
            name = self._get_str(param, "name")
            if name:
                names.append(name)
            schema = self._get_attr(param, "schema", None)
            names.extend(self._collect_schema_field_names(schema))

        request_body = self._get_attr(api, "request_body", None) or self._get_attr(api, "requestBody", None)
        if request_body is not None:
            names.extend(self._collect_schema_field_names(self._extract_schema_from_container(request_body)))

        for response in self._iter_responses(api):
            names.extend(self._collect_schema_field_names(self._extract_schema_from_container(response)))

        cleaned: List[str] = []
        seen = set()
        for item in names:
            text = str(item).strip()
            norm = self._normalize_token(text).replace(" ", "").replace("_", "")
            if not text or norm in self.IGNORED_FIELD_NAMES:
                continue
            if text not in seen:
                seen.add(text)
                cleaned.append(text)
        return cleaned

    def _collect_schema_field_names(self, schema: Any, visited_refs: Optional[set[str]] = None) -> List[str]:
        if schema is None:
            return []

        if visited_refs is None:
            visited_refs = set()

        schema = self._coerce_schema_to_dict(schema)
        if not isinstance(schema, dict):
            return []

        # 处理 $ref
        ref = schema.get("$ref")
        if isinstance(ref, str):
            if ref in visited_refs:
                return []
            visited_refs.add(ref)
            resolved = self._resolve_schema_ref(ref)
            return self._collect_schema_field_names(resolved, visited_refs)

        names: List[str] = []

        properties = schema.get("properties") or {}
        if isinstance(properties, dict):
            for key, value in properties.items():
                names.append(str(key))
                names.extend(self._collect_schema_field_names(value, visited_refs))

        items = schema.get("items")
        if items is not None:
            names.extend(self._collect_schema_field_names(items, visited_refs))

        additional_properties = schema.get("additionalProperties")
        if isinstance(additional_properties, dict):
            names.extend(self._collect_schema_field_names(additional_properties, visited_refs))

        for union_key in ("allOf", "anyOf", "oneOf"):
            for child in schema.get(union_key, []) or []:
                names.extend(self._collect_schema_field_names(child, visited_refs))

        return names

    def _extract_resource_tokens(self, api: ApiSpec) -> List[str]:
        path = self._get_str(api, "path")
        tokens = [
            token for token in re.split(r"[^a-zA-Z0-9_]+", path)
            if token and not token.startswith("{")
        ]

        low_signal = {
            "api", "v1", "v2", "v3", "admin", "openapi", "mock", "internal",
            "home", "digital", "slate"
        }
        normalized_tokens = [self._normalize_token(token).replace(" ", "") for token in tokens]
        action_words = {w.replace(" ", "") for w in self._flatten_action_keywords()}
        resource_tokens = [
            token for token in normalized_tokens
            if token and token not in low_signal and token not in action_words
        ]
        if not resource_tokens:
            resource_tokens = ["generic"]
        return resource_tokens[:6]

    # ------------------------------------------------------------------
    # 通用兼容工具
    # ------------------------------------------------------------------
    def _iter_responses(self, api: ApiSpec) -> Iterable[Any]:
        responses = self._get_attr(api, "responses", [])
        if isinstance(responses, dict):
            return responses.values()
        return responses or []

    def _extract_schema_from_container(self, container: Any) -> Any:
        content = self._get_attr(container, "content", None)
        if isinstance(content, dict):
            for value in content.values():
                schema = self._get_attr(value, "schema", None)
                if schema is not None:
                    return schema

        schema = self._get_attr(container, "schema", None)
        if schema is not None:
            return schema

        if isinstance(container, dict) and any(
            key in container for key in ("$ref", "properties", "items", "allOf", "anyOf", "oneOf")
        ):
            return container

        return None

    def _resolve_schema_ref(self, ref: str) -> Any:
        """
        支持解析：
        - #/components/schemas/SchemaName
        - 直接传入 SchemaName（兼容自定义预处理）
        """
        if not ref:
            return None

        key = ref.split("/")[-1]
        if key in self.schema_registry:
            return self.schema_registry[key]

        return None

    @staticmethod
    def _coerce_schema_to_dict(schema: Any) -> Any:
        if schema is None:
            return None
        if isinstance(schema, dict):
            return schema
        if hasattr(schema, "model_dump"):
            try:
                return schema.model_dump(by_alias=True)
            except TypeError:
                return schema.model_dump()
        if hasattr(schema, "dict"):
            try:
                return schema.dict(by_alias=True)  # type: ignore[call-arg]
            except TypeError:
                return schema.dict()  # type: ignore[call-arg]
        return schema

    def _flatten_action_keywords(self) -> set[str]:
        values = set()
        for words in self.action_keywords.values():
            values.update(words)
        return values

    @staticmethod
    def _normalize_token(value: str) -> str:
        text = (value or "").strip()
        if not text:
            return ""
        # 先切驼峰，再转小写，避免 userId -> userid 无法分词
        text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
        text = text.lower()
        text = text.replace("-", " ").replace("/", " ").replace(".", " ")
        text = text.replace("{", " ").replace("}", " ")
        text = text.replace("__", "_")
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    @staticmethod
    def _get_attr(obj: Any, name: str, default: Any = None) -> Any:
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)

    def _get_str(self, obj: Any, name: str, default: str = "") -> str:
        value = self._get_attr(obj, name, default)
        if value is None:
            return default
        return str(value)
