'''
这段代码的主要作用就是把接口定义文件整理成一个统一、可检索的 API 注册表，
供后续的 ApiRunner / FlowEngine 按名称稳定地找到对应接口及其补充语义信息。
'''
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


class ApiRegistryError(RuntimeError):
    pass


@dataclass
class ApiRegistryItem:
    operation_id: str
    method: str
    path: str
    tags: List[str]
    summary: str
    description: str
    servers: List[str]
    raw: Dict[str, Any]
    inferred: Dict[str, Any]

    @property
    def primary_key(self) -> str:
        if self.operation_id:
            return self.operation_id
        return f"{self.method.upper()} {self.path}"


class ApiRegistry:
    """
    Stage2 资产注册中心。

    目标：
    1. 从 api_index.json 加载统一接口定义。
    2. 可选关联 api_inferred.json 中的语义补全结果。
    3. 为 ApiRunner / FlowEngine 提供稳定、可解释的接口查找能力。
    """

    def __init__(self, items: List[ApiRegistryItem]):
        self._items = items
        self._index: Dict[str, ApiRegistryItem] = {}
        for item in items:
            for candidate in self._build_candidates(item):
                self._index.setdefault(candidate, item)

    @classmethod
    def from_files(cls, api_index_path: str, api_inferred_path: Optional[str] = None) -> "ApiRegistry":
        api_index = json.loads(Path(api_index_path).read_text(encoding="utf-8"))
        inferred_map = cls._load_inferred_map(api_inferred_path)

        servers = api_index.get("servers") or []
        items: List[ApiRegistryItem] = []
        for raw_item in api_index.get("items", []):
            operation_id = raw_item.get("operation_id") or ""
            method = (raw_item.get("method") or "GET").upper()
            path = raw_item.get("path") or "/"
            inferred = inferred_map.get(operation_id) or inferred_map.get(f"{method} {path}") or {}
            items.append(
                ApiRegistryItem(
                    operation_id=operation_id,
                    method=method,
                    path=path,
                    tags=raw_item.get("tags") or [],
                    summary=raw_item.get("summary") or "",
                    description=raw_item.get("description") or "",
                    servers=servers,
                    raw=raw_item,
                    inferred=inferred,
                )
            )
        return cls(items)

    @staticmethod
    def _load_inferred_map(api_inferred_path: Optional[str]) -> Dict[str, Dict[str, Any]]:
        if not api_inferred_path:
            return {}
        path = Path(api_inferred_path)
        if not path.exists():
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
        records = raw.get("items") if isinstance(raw, dict) else raw
        result: Dict[str, Dict[str, Any]] = {}
        for item in records or []:
            api_name = item.get("api_name") or item.get("operation_id") or item.get("key")
            if api_name:
                result[api_name] = item
        return result

    @staticmethod
    def _normalize(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", value.lower())

    def _build_candidates(self, item: ApiRegistryItem) -> List[str]:
        candidates = [
            item.primary_key,
            item.operation_id,
            f"{item.method.upper()} {item.path}",
            self._normalize(item.primary_key),
            self._normalize(item.operation_id),
            self._normalize(f"{item.method.upper()} {item.path}"),
        ]
        return [x for x in candidates if x]

    def get(self, api_name: str) -> ApiRegistryItem:
        candidates = [api_name, self._normalize(api_name)]
        for candidate in candidates:
            if candidate in self._index:
                return self._index[candidate]
        raise ApiRegistryError(f"API not found in registry: {api_name}")
