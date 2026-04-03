from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


def _normalize(value: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', (value or '').lower())


@dataclass
class ApiKnowledge:
    api_name: str
    method: str
    path: str
    summary: str = ''
    description: str = ''
    tags: List[str] = field(default_factory=list)
    inferred: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def action(self) -> str:
        for key in ('action', 'primary_action'):
            value = self.inferred.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip().lower()
        text = ' '.join([self.api_name, self.method, self.path, self.summary, self.description]).lower()
        rules = [
            ('login', ['login', 'signin', 'token', 'auth']),
            ('create', ['create', 'add', 'save', 'insert', 'new']),
            ('update', ['update', 'edit', 'modify']),
            ('delete', ['delete', 'remove']),
            ('detail', ['detail', 'info', 'getbyid']),
            ('query', ['list', 'query', 'search', 'page']),
            ('approve', ['approve', 'audit', 'review', 'check']),
            ('reject', ['reject', 'refuse']),
            ('enable', ['enable', 'activate', 'open']),
            ('disable', ['disable', 'deactivate', 'forbid', 'close']),
            ('import', ['import', 'upload']),
            ('export', ['export', 'download']),
        ]
        for name, words in rules:
            if any(word in text for word in words):
                return name
        if self.method.upper() == 'GET':
            return 'query'
        if self.method.upper() == 'POST':
            return 'create'
        if self.method.upper() in ('PUT', 'PATCH'):
            return 'update'
        if self.method.upper() == 'DELETE':
            return 'delete'
        return 'query'

    @property
    def review_status(self) -> str:
        value = self.inferred.get('review_status')
        return str(value) if value else 'pending'

    @property
    def confidence(self) -> float:
        value = self.inferred.get('confidence')
        try:
            return float(value)
        except Exception:
            return 0.65

    @property
    def purpose(self) -> str:
        value = self.inferred.get('purpose')
        if isinstance(value, str) and value.strip():
            return value.strip()
        if self.summary:
            return self.summary
        return f'{self.method.upper()} {self.path}'

    @property
    def risks(self) -> List[str]:
        raw_risks = self.inferred.get('risks') or self.inferred.get('risk_flags') or []
        if isinstance(raw_risks, list):
            return [str(x) for x in raw_risks if str(x).strip()]
        return [str(raw_risks)] if raw_risks else []

    @property
    def key_fields(self) -> List[str]:
        raw_fields = self.inferred.get('key_fields') or []
        if isinstance(raw_fields, list):
            return [str(x) for x in raw_fields if str(x).strip()]
        return []

    @property
    def preconditions(self) -> List[str]:
        value = self.inferred.get('preconditions') or []
        if isinstance(value, list):
            return [str(x) for x in value if str(x).strip()]
        return []

    @property
    def assertions(self) -> List[str]:
        value = self.inferred.get('assertions') or []
        if isinstance(value, list):
            return [str(x) for x in value if str(x).strip()]
        return []

    @property
    def requires_auth(self) -> bool:
        candidates = [
            self.inferred.get('auth_required'),
            'auth' in [x.lower() for x in self.tags],
            self.action not in ('login',),
        ]
        return bool(any(candidates))

    @property
    def resource(self) -> str:
        tokens = [seg for seg in self.path.split('/') if seg and not seg.startswith('{')]
        tokens = [x for x in tokens if x.lower() not in {'api', 'v1', 'v2', 'internal'}]
        if self.inferred.get('resource'):
            return str(self.inferred['resource'])
        if self.inferred.get('resource_tokens'):
            raw = self.inferred.get('resource_tokens') or []
            if isinstance(raw, list) and raw:
                return str(raw[0])
        if tokens:
            return tokens[-1].lower()
        if self.tags:
            return self.tags[0].lower()
        return 'general'


class Stage5AssetStore:
    """Load stage2 assets and expose normalized API knowledge for stage5 generators."""

    def __init__(self, items: List[ApiKnowledge]):
        self.items = items
        self._index: Dict[str, ApiKnowledge] = {}
        for item in items:
            for key in {
                item.api_name,
                f'{item.method.upper()} {item.path}',
                _normalize(item.api_name),
                _normalize(f'{item.method.upper()} {item.path}'),
            }:
                if key:
                    self._index.setdefault(key, item)

    @classmethod
    def from_files(cls, api_index_path: str | Path, api_inferred_path: Optional[str | Path] = None) -> 'Stage5AssetStore':
        api_index = json.loads(Path(api_index_path).read_text(encoding='utf-8'))
        inferred_map = cls._load_inferred_map(api_inferred_path)
        items: List[ApiKnowledge] = []
        for raw_item in api_index.get('items', []):
            operation_id = raw_item.get('operation_id') or f"{raw_item.get('method', 'GET').upper()} {raw_item.get('path', '/')}"
            method = (raw_item.get('method') or 'GET').upper()
            path = raw_item.get('path') or '/'
            inferred = inferred_map.get(operation_id) or inferred_map.get(f'{method} {path}') or {}
            items.append(
                ApiKnowledge(
                    api_name=operation_id,
                    method=method,
                    path=path,
                    summary=raw_item.get('summary') or '',
                    description=raw_item.get('description') or '',
                    tags=raw_item.get('tags') or [],
                    inferred=inferred,
                    raw=raw_item,
                )
            )
        return cls(items)

    @staticmethod
    def _load_inferred_map(path: Optional[str | Path]) -> Dict[str, Dict[str, Any]]:
        if not path:
            return {}
        p = Path(path)
        if not p.exists():
            return {}
        raw = json.loads(p.read_text(encoding='utf-8'))
        records = raw.get('items') if isinstance(raw, dict) else raw
        result: Dict[str, Dict[str, Any]] = {}
        for item in records or []:
            if not isinstance(item, dict):
                continue
            api_name = item.get('api_name') or item.get('operation_id') or item.get('key')
            if api_name:
                result[str(api_name)] = item
                if item.get('method') and item.get('path'):
                    result[f"{str(item['method']).upper()} {item['path']}"] = item
        return result

    def get(self, api_name: str) -> ApiKnowledge:
        item = self._index.get(api_name) or self._index.get(_normalize(api_name))
        if not item:
            raise KeyError(f'API not found in stage5 assets: {api_name}')
        return item

    def by_action(self, action: str) -> List[ApiKnowledge]:
        return [item for item in self.items if item.action == action]

    def by_resource(self, resource: str) -> List[ApiKnowledge]:
        return [item for item in self.items if item.resource == resource]
