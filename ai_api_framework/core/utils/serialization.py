from __future__ import annotations

import json
from typing import Any


def safe_json_dumps(data: Any, ensure_ascii: bool = False, indent: int = 2) -> str:
    return json.dumps(make_json_safe(data), ensure_ascii=ensure_ascii, indent=indent, default=str)


def make_json_safe(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value

    if isinstance(value, bytes):
        return f"<bytes:{len(value)}>"

    if isinstance(value, dict):
        return {str(k): make_json_safe(v) for k, v in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [make_json_safe(v) for v in value]

    return str(value)
