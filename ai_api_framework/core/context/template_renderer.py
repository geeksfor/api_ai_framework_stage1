from __future__ import annotations

import re
from typing import Any

_PLACEHOLDER_PATTERN = re.compile(r"\$\{([^}]+)\}")


def render_data(data: Any, context) -> Any:
    if isinstance(data, dict):
        return {key: render_data(value, context) for key, value in data.items()}
    if isinstance(data, list):
        return [render_data(item, context) for item in data]
    if isinstance(data, tuple):
        return tuple(render_data(item, context) for item in data)
    if isinstance(data, str):
        return render_string(data, context)
    return data


def render_string(template: str, context) -> Any:
    exact_match = _PLACEHOLDER_PATTERN.fullmatch(template)
    if exact_match:
        return context.get(exact_match.group(1))

    def _replace(match: re.Match) -> str:
        key = match.group(1)
        value = context.get(key)
        return "" if value is None else str(value)

    return _PLACEHOLDER_PATTERN.sub(_replace, template)
