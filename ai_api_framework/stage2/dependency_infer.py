from __future__ import annotations

"""
管理后台场景的接口依赖推断器。

职责：
1. 根据接口动作、资源域、path/tag 相似度推断前置步骤与后续步骤；
2. 给 Flow 生成、Case 编排提供“接口之间可能怎么串”的先验；
3. 输出稳定、可解释的依赖摘要，而不是一次性复杂图算法。

适用场景：
- 登录后查询 / 详情 / 新增 / 更新 / 删除
- 新增后详情 / 列表校验
- 审批/驳回后详情 / 列表校验
- 导入后列表校验 / 导出前查询
- 启用/禁用/绑定/解绑后详情 / 列表校验
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .field_infer_rules import FieldInferRules
    from .spec_models import ApiIndex, ApiSpec
except Exception:  # pragma: no cover - 兼容直接拷贝到不同工程结构的场景
    ApiIndex = Any  # type: ignore
    ApiSpec = Any  # type: ignore
    from field_infer_rules import FieldInferRules  # type: ignore


@dataclass
class DependencyCandidate:
    """单条依赖候选。"""

    operation_key: str
    relation: str
    reason: str
    score: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "operation_key": self.operation_key,
            "relation": self.relation,
            "reason": self.reason,
            "score": round(self.score, 2),
        }


class DependencyInfer:
    """
    管理后台接口依赖推断器。

    输出结构示例：
    {
      "GET /users": {
        "action": "query",
        "resource_tokens": ["users"],
        "prerequisites": [...],
        "follow_ups": [...],
        "same_domain": [...],
        "summary": "..."
      }
    }
    """

    def __init__(self, rule_engine: Optional[FieldInferRules] = None) -> None:
        self.rule_engine = rule_engine or FieldInferRules()

        # 关系模板：不同动作通常会连接到什么动作。
        # 重点适配管理后台，而不是支付/退款域。
        self.action_dependency_templates: Dict[str, Dict[str, Sequence[Tuple[str, float, str]]]] = {
            "login": {
                "follow_ups": (
                    ("query", 0.96, "登录后通常进入列表/查询页"),
                    ("detail", 0.86, "登录后可能读取个人信息或详情"),
                    ("create", 0.72, "登录后可执行新增类操作"),
                    ("approve", 0.68, "登录后可执行审批类操作"),
                )
            },
            "create": {
                "prerequisites": (("login", 0.86, "新增通常要求已登录并具备权限"),),
                "follow_ups": (
                    ("detail", 0.95, "新增后通常会校验详情"),
                    ("query", 0.92, "新增后通常会校验列表可见"),
                    ("update", 0.55, "新增后可能继续编辑完善数据"),
                ),
            },
            "update": {
                "prerequisites": (
                    ("login", 0.84, "更新通常要求已登录并具备权限"),
                    ("detail", 0.58, "更新前通常先查看详情或读取旧数据"),
                ),
                "follow_ups": (
                    ("detail", 0.93, "更新后通常会校验详情"),
                    ("query", 0.90, "更新后通常会校验列表显示"),
                ),
            },
            "delete": {
                "prerequisites": (
                    ("login", 0.84, "删除通常要求已登录并具备权限"),
                    ("query", 0.64, "删除前通常先定位待删数据"),
                    ("detail", 0.54, "删除前可能先确认详情"),
                ),
                "follow_ups": (
                    ("query", 0.96, "删除后通常校验列表消失"),
                    ("detail", 0.78, "删除后可能校验详情不可见/报错"),
                ),
            },
            "query": {
                "prerequisites": (("login", 0.80, "后台查询通常要求已登录"),),
                "follow_ups": (
                    ("detail", 0.88, "列表查询后通常点进详情"),
                    ("export", 0.72, "查询结果常用于导出"),
                ),
            },
            "detail": {
                "prerequisites": (
                    ("login", 0.80, "后台详情通常要求已登录"),
                    ("query", 0.55, "详情前常先在列表中定位记录"),
                ),
                "follow_ups": (
                    ("update", 0.66, "查看详情后可能进行编辑"),
                    ("approve", 0.63, "查看详情后可能进行审批"),
                    ("reject", 0.61, "查看详情后可能进行驳回"),
                    ("delete", 0.52, "查看详情后可能进行删除"),
                ),
            },
            "approve": {
                "prerequisites": (
                    ("login", 0.88, "审批通常要求已登录并具备权限"),
                    ("detail", 0.83, "审批前通常需要查看详情"),
                    ("query", 0.58, "审批对象常从列表进入"),
                ),
                "follow_ups": (
                    ("detail", 0.95, "审批后通常校验详情状态"),
                    ("query", 0.92, "审批后通常校验列表状态"),
                ),
            },
            "reject": {
                "prerequisites": (
                    ("login", 0.88, "驳回通常要求已登录并具备权限"),
                    ("detail", 0.84, "驳回前通常需要查看详情并填写原因"),
                    ("query", 0.56, "驳回对象常从列表进入"),
                ),
                "follow_ups": (
                    ("detail", 0.95, "驳回后通常校验详情状态与原因"),
                    ("query", 0.90, "驳回后通常校验列表状态"),
                ),
            },
            "enable": {
                "prerequisites": (
                    ("login", 0.84, "启用通常要求已登录并具备权限"),
                    ("detail", 0.60, "启用前可能查看当前状态"),
                ),
                "follow_ups": (
                    ("detail", 0.93, "启用后通常校验详情状态"),
                    ("query", 0.88, "启用后通常校验列表状态"),
                ),
            },
            "disable": {
                "prerequisites": (
                    ("login", 0.84, "禁用通常要求已登录并具备权限"),
                    ("detail", 0.60, "禁用前可能查看当前状态"),
                ),
                "follow_ups": (
                    ("detail", 0.93, "禁用后通常校验详情状态"),
                    ("query", 0.88, "禁用后通常校验列表状态"),
                ),
            },
            "assign": {
                "prerequisites": (
                    ("login", 0.85, "分配通常要求已登录并具备权限"),
                    ("detail", 0.66, "分配前通常先查看对象详情"),
                ),
                "follow_ups": (
                    ("detail", 0.92, "分配后通常校验详情中的归属关系"),
                    ("query", 0.85, "分配后通常校验列表字段"),
                ),
            },
            "bind": {
                "prerequisites": (
                    ("login", 0.84, "绑定通常要求已登录并具备权限"),
                    ("detail", 0.60, "绑定前通常查看两边对象状态"),
                ),
                "follow_ups": (
                    ("detail", 0.92, "绑定后通常校验详情中的关联信息"),
                    ("query", 0.82, "绑定后通常校验列表关系字段"),
                    ("unbind", 0.42, "绑定完成后可能执行解绑回归"),
                ),
            },
            "unbind": {
                "prerequisites": (
                    ("login", 0.84, "解绑通常要求已登录并具备权限"),
                    ("detail", 0.60, "解绑前通常确认当前已绑定"),
                ),
                "follow_ups": (
                    ("detail", 0.92, "解绑后通常校验详情中的关联已移除"),
                    ("query", 0.82, "解绑后通常校验列表关系字段"),
                ),
            },
            "import": {
                "prerequisites": (
                    ("login", 0.86, "导入通常要求已登录并具备权限"),
                    ("export", 0.35, "导入前有时会先下载模板"),
                ),
                "follow_ups": (
                    ("query", 0.96, "导入后通常校验列表结果"),
                    ("detail", 0.74, "导入后可能抽样校验详情"),
                ),
            },
            "export": {
                "prerequisites": (
                    ("login", 0.82, "导出通常要求已登录并具备权限"),
                    ("query", 0.72, "导出通常依赖筛选条件或查询结果"),
                ),
                "follow_ups": (),
            },
            "submit": {
                "prerequisites": (
                    ("login", 0.84, "提交通常要求已登录并具备权限"),
                    ("detail", 0.58, "提交前通常会校验当前内容"),
                ),
                "follow_ups": (
                    ("detail", 0.90, "提交后通常校验详情状态"),
                    ("query", 0.86, "提交后通常校验列表状态"),
                    ("approve", 0.55, "提交后通常进入审批流"),
                ),
            },
            "cancel": {
                "prerequisites": (
                    ("login", 0.84, "撤销通常要求已登录并具备权限"),
                    ("detail", 0.60, "撤销前通常先看当前状态"),
                ),
                "follow_ups": (
                    ("detail", 0.90, "撤销后通常校验详情状态"),
                    ("query", 0.86, "撤销后通常校验列表状态"),
                ),
            },
            "reset": {
                "prerequisites": (
                    ("login", 0.85, "重置通常要求已登录并具备权限"),
                    ("detail", 0.52, "重置前通常确认对象"),
                ),
                "follow_ups": (
                    ("detail", 0.90, "重置后通常校验详情或默认值"),
                    ("query", 0.72, "重置后通常校验列表状态"),
                ),
            },
        }

    def infer(self, index: ApiIndex) -> Dict[str, Dict[str, Any]]:
        """
        对整个 ApiIndex 做依赖推断。

        返回：
        {
          "GET /users": {
            "action": "query",
            "resource_tokens": ["users"],
            "prerequisites": [...],
            "follow_ups": [...],
            "same_domain": [...],
            "summary": "..."
          }
        }
        """
        items = list(self._get_items(index))
        if not items:
            return {}

        # 先为每个接口做规则推断，方便拿到动作、资源、鉴权等先验。
        rule_map: Dict[str, Dict[str, Any]] = {}
        for api in items:
            op_key = self._operation_key(api)
            rule_map[op_key] = self.rule_engine.infer(api)

        action_groups: Dict[str, List[Any]] = defaultdict(list)
        resource_groups: Dict[str, List[Any]] = defaultdict(list)
        tag_groups: Dict[str, List[Any]] = defaultdict(list)
        for api in items:
            op_key = self._operation_key(api)
            action_groups[rule_map[op_key]["action"]].append(api)
            for token in rule_map[op_key].get("resource_tokens", []):
                resource_groups[token].append(api)
            for tag in self._get_tags(api):
                tag_groups[tag].append(api)

        result: Dict[str, Dict[str, Any]] = {}
        for api in items:
            op_key = self._operation_key(api)
            rule_summary = rule_map[op_key]
            action = rule_summary["action"]
            resources = rule_summary.get("resource_tokens", [])

            prerequisites = self._build_relation_candidates(
                current_api=api,
                current_action=action,
                current_resources=resources,
                items=items,
                rule_map=rule_map,
                relation_type="prerequisites",
            )
            follow_ups = self._build_relation_candidates(
                current_api=api,
                current_action=action,
                current_resources=resources,
                items=items,
                rule_map=rule_map,
                relation_type="follow_ups",
            )
            same_domain = self._build_same_domain_candidates(api, items, rule_map)

            result[op_key] = {
                "action": action,
                "resource_tokens": resources,
                "prerequisites": [c.to_dict() for c in prerequisites],
                "follow_ups": [c.to_dict() for c in follow_ups],
                "same_domain": [c.to_dict() for c in same_domain],
                "summary": self._build_summary(op_key, action, resources, prerequisites, follow_ups),
            }

        return result

    # 兼容不同调用方可能使用的名字。
    def infer_dependencies(self, index: ApiIndex) -> Dict[str, Dict[str, Any]]:
        return self.infer(index)

    # ------------------------------------------------------------------
    # 核心关系推断
    # ------------------------------------------------------------------
    def _build_relation_candidates(
        self,
        current_api: ApiSpec,
        current_action: str,
        current_resources: Sequence[str],
        items: Sequence[ApiSpec],
        rule_map: Dict[str, Dict[str, Any]],
        relation_type: str,
    ) -> List[DependencyCandidate]:
        templates = self.action_dependency_templates.get(current_action, {})
        template_targets = templates.get(relation_type, ())
        candidates: List[DependencyCandidate] = []
        current_key = self._operation_key(current_api)

        for target_action, base_score, template_reason in template_targets:
            for other_api in items:
                other_key = self._operation_key(other_api)
                if other_key == current_key:
                    continue

                other_rule = rule_map[other_key]
                if other_rule["action"] != target_action:
                    continue

                similarity_score, similarity_reason = self._resource_similarity(
                    current_resources,
                    other_rule.get("resource_tokens", []),
                    current_api,
                    other_api,
                )

                # 没有关联资源也允许建立弱依赖，比如 login -> query。
                final_score = min(0.99, base_score * 0.75 + similarity_score * 0.25)
                if final_score < 0.45:
                    continue

                reason = f"{template_reason}; {similarity_reason}"
                candidates.append(
                    DependencyCandidate(
                        operation_key=other_key,
                        relation=relation_type[:-1] if relation_type.endswith("s") else relation_type,
                        reason=reason,
                        score=final_score,
                    )
                )

        return self._sort_and_trim(candidates)

    def _build_same_domain_candidates(
        self,
        current_api: ApiSpec,
        items: Sequence[ApiSpec],
        rule_map: Dict[str, Dict[str, Any]],
    ) -> List[DependencyCandidate]:
        current_key = self._operation_key(current_api)
        current_resources = rule_map[current_key].get("resource_tokens", [])
        current_tags = set(self._get_tags(current_api))

        candidates: List[DependencyCandidate] = []
        for other_api in items:
            other_key = self._operation_key(other_api)
            if other_key == current_key:
                continue

            other_resources = rule_map[other_key].get("resource_tokens", [])
            resource_score, resource_reason = self._resource_similarity(
                current_resources,
                other_resources,
                current_api,
                other_api,
            )
            other_tags = set(self._get_tags(other_api))
            tag_overlap = current_tags & other_tags
            tag_score = 0.18 if tag_overlap else 0.0

            total_score = min(0.95, resource_score + tag_score)
            if total_score < 0.55:
                continue

            reason = resource_reason
            if tag_overlap:
                reason += f"; shared tags={sorted(tag_overlap)}"

            candidates.append(
                DependencyCandidate(
                    operation_key=other_key,
                    relation="same_domain",
                    reason=reason,
                    score=total_score,
                )
            )

        return self._sort_and_trim(candidates, limit=6)

    def _resource_similarity(
        self,
        current_resources: Sequence[str],
        other_resources: Sequence[str],
        current_api: ApiSpec,
        other_api: ApiSpec,
    ) -> Tuple[float, str]:
        current_set = set(current_resources or [])
        other_set = set(other_resources or [])
        overlap = current_set & other_set

        if overlap and overlap != {"generic"}:
            score = 0.92 if len(overlap) >= 2 else 0.76
            return score, f"shared resources={sorted(overlap)}"

        # 退化到 path 片段相似度。
        current_path_tokens = set(self._path_tokens(current_api))
        other_path_tokens = set(self._path_tokens(other_api))
        path_overlap = current_path_tokens & other_path_tokens
        if path_overlap:
            return 0.58, f"shared path tokens={sorted(path_overlap)}"

        return 0.32, "weak relation inferred by action template only"

    # ------------------------------------------------------------------
    # 结果收尾
    # ------------------------------------------------------------------
    @staticmethod
    def _sort_and_trim(candidates: Iterable[DependencyCandidate], limit: int = 5) -> List[DependencyCandidate]:
        dedup: Dict[str, DependencyCandidate] = {}
        for item in candidates:
            current = dedup.get(item.operation_key)
            if current is None or item.score > current.score:
                dedup[item.operation_key] = item
        return sorted(dedup.values(), key=lambda x: (-x.score, x.operation_key))[:limit]

    def _build_summary(
        self,
        operation_key: str,
        action: str,
        resources: Sequence[str],
        prerequisites: Sequence[DependencyCandidate],
        follow_ups: Sequence[DependencyCandidate],
    ) -> str:
        pre_desc = ", ".join(c.operation_key for c in prerequisites[:3]) or "none"
        next_desc = ", ".join(c.operation_key for c in follow_ups[:3]) or "none"
        resource_desc = ", ".join(resources) or "generic"
        return (
            f"{operation_key} inferred as action={action}, resources={resource_desc}; "
            f"prerequisites={pre_desc}; follow_ups={next_desc}."
        )

    # ------------------------------------------------------------------
    # 兼容工具
    # ------------------------------------------------------------------
    def _get_items(self, index: ApiIndex) -> Iterable[ApiSpec]:
        if index is None:
            return []
        if isinstance(index, dict):
            return index.get("items", []) or []
        return getattr(index, "items", []) or []

    @staticmethod
    def _operation_key(api: ApiSpec) -> str:
        method = str(DependencyInfer._get_attr(api, "method", "")).upper()
        path = str(DependencyInfer._get_attr(api, "path", "")).strip() or "<unknown-path>"
        operation_id = str(DependencyInfer._get_attr(api, "operation_id", "")).strip()
        if operation_id:
            return f"{method} {path} [{operation_id}]"
        return f"{method} {path}"

    @staticmethod
    def _get_tags(api: ApiSpec) -> List[str]:
        tags = DependencyInfer._get_attr(api, "tags", []) or []
        return [str(tag).strip().lower() for tag in tags if str(tag).strip()]

    @staticmethod
    def _path_tokens(api: ApiSpec) -> List[str]:
        path = str(DependencyInfer._get_attr(api, "path", ""))
        tokens = [token.strip("{} ").lower() for token in path.split("/") if token.strip("{} ")]
        ignored = {"api", "v1", "v2", "admin"}
        return [token for token in tokens if token not in ignored]

    @staticmethod
    def _get_attr(obj: Any, name: str, default: Any = None) -> Any:
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(name, default)
        return getattr(obj, name, default)
