'''
管理一份可嵌套的上下文数据，支持按“点路径”读取、写入、批量设置，以及把上下文变量渲染到其他数据结构里。
'''
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict

from ai_api_framework.core.context.template_renderer import render_data


class ContextKeyError(KeyError):
    pass


class ContextManager:
    def __init__(self, initial: Dict[str, Any] | None = None):
        self._store: Dict[str, Any] = deepcopy(initial or {})

    def get(self, key: str, default: Any = None) -> Any:
        parts = key.split(".")
        current = self._store
        for idx, part in enumerate(parts):
            if isinstance(current, dict) and part in current:
                current = current[part]
                continue
            if isinstance(current, list) and part.isdigit():
                current = current[int(part)]
                continue
            if default is not None:
                return default
            raise ContextKeyError(f"Context key not found: {'.'.join(parts[: idx + 1])}")
        return current

    def set(self, key: str, value: Any) -> None:
        parts = key.split(".")
        current = self._store
        for part in parts[:-1]:
            if part not in current or not isinstance(current[part], dict):
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value

    def bulk_set(self, payload: Dict[str, Any]) -> None:
        for key, value in payload.items():
            self.set(key, value)

    def render(self, data: Any) -> Any:
        return render_data(data, self)

    def snapshot(self) -> Dict[str, Any]:
        return deepcopy(self._store)
