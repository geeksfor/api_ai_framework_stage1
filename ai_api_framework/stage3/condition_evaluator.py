from __future__ import annotations

import ast
import re
from typing import Any, Optional

from ai_api_framework.core.context.context_manager import ContextManager


class ConditionEvaluationError(RuntimeError):
    pass


class ConditionEvaluator:
    """
    Day14：条件执行器。

    支持：
    - ${var} == "x"
    - ${count} > 0
    - ${status} in ["APPROVED", "REJECTED"]
    - and / or / not
    """

    _pattern = re.compile(r"\$\{\s*([^}]+?)\s*\}")
    _allowed_nodes = (
        ast.Expression,
        ast.BoolOp,
        ast.BinOp,
        ast.UnaryOp,
        ast.Compare,
        ast.Name,
        ast.Load,
        ast.Constant,
        ast.List,
        ast.Tuple,
        ast.Dict,
        ast.And,
        ast.Or,
        ast.Not,
        ast.Eq,
        ast.NotEq,
        ast.Gt,
        ast.GtE,
        ast.Lt,
        ast.LtE,
        ast.In,
        ast.NotIn,
        ast.Is,
        ast.IsNot,
    )

    def should_run(self, expression: Optional[str], context: ContextManager) -> bool:
        if expression is None or str(expression).strip() == "":
            return True
        rendered = self.render_expression(expression, context)
        return bool(self._safe_eval(rendered))

    def render_expression(self, expression: str, context: ContextManager) -> str:
        def _replace(match: re.Match[str]) -> str:
            key = match.group(1).strip()
            try:
                value = context.get(key)
            except Exception:
                value = None
            return repr(value)

        return self._pattern.sub(_replace, expression)

    def _safe_eval(self, expression: str) -> Any:
        try:
            node = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ConditionEvaluationError(f"Invalid expression syntax: {expression}") from exc

        for child in ast.walk(node):
            if not isinstance(child, self._allowed_nodes):
                raise ConditionEvaluationError(
                    f"Unsafe expression node: {type(child).__name__} in expression: {expression}"
                )
        return eval(compile(node, "<condition>", "eval"), {"__builtins__": {}}, {})
