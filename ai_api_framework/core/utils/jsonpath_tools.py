from __future__ import annotations

from typing import Any, List

from jsonpath_ng.ext import parse


def extract_jsonpath(data: Any, expression: str) -> List[Any]:
    jsonpath_expr = parse(expression)
    return [match.value for match in jsonpath_expr.find(data)]


def extract_first(data: Any, expression: str, default: Any = None) -> Any:
    matches = extract_jsonpath(data, expression)
    if not matches:
        return default
    return matches[0]
