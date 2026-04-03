from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import json
import yaml

from ai_api_framework.stage5.ai_provider import AiProviderProtocol, RuleBasedAiProvider
from ai_api_framework.stage5.assets import ApiKnowledge, Stage5AssetStore


class CaseGenerator:
    """Day21-Day22: generate test points and draft ApiCase assets from stage2 knowledge."""

    def __init__(self, asset_store: Stage5AssetStore, ai_provider: Optional[AiProviderProtocol] = None):
        self.asset_store = asset_store
        self.ai_provider = ai_provider or RuleBasedAiProvider()

    def generate_test_points(self, output_dir: str = 'outputs/ai') -> Dict[str, Path]:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / 'test_points_stage5.json'
        md_path = out_dir / 'test_points_stage5.md'

        payload: List[Dict[str, Any]] = []
        sections: List[str] = ['# Stage5 AI Test Points', '']
        for api in self.asset_store.items:
            points = self.ai_provider.build_test_points(api)
            payload.append({
                'api_name': api.api_name,
                'method': api.method,
                'path': api.path,
                'purpose': api.purpose,
                'confidence': api.confidence,
                'review_status': api.review_status,
                'test_points': points,
            })
            sections.append(f'## {api.api_name} ({api.method} {api.path})')
            sections.append(f'- purpose: {api.purpose}')
            sections.append(f'- confidence: {api.confidence}')
            for point in points:
                sections.append(f"- [{point['category']}] {point['title']}")
            sections.append('')

        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        md_path.write_text('\n'.join(sections), encoding='utf-8')
        return {'json': json_path, 'markdown': md_path}

    def generate_draft_cases(self, output_dir: str = 'cases/drafts/api') -> List[Path]:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        generated: List[Path] = []
        for api in self.asset_store.items:
            payload = self._build_draft_case(api)
            path = out_dir / f'{api.api_name}.yaml'
            path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding='utf-8')
            generated.append(path)
        return generated

    def _build_draft_case(self, api: ApiKnowledge) -> Dict[str, Any]:
        assertions = [{'type': 'status_code', 'expected': 200}]
        if api.action == 'login':
            assertions.append({'type': 'not_empty', 'path': '$.data'})
        draft: Dict[str, Any] = {
            'api_name': api.api_name,
            'name': f'draft_{api.api_name}',
            'request_overrides': {},
            'extract': {},
            'assertions': assertions,
            'tags': ['draft', *api.tags],
            'review_status': 'pending',
            'confidence': round(api.confidence, 2),
            'source': 'stage5_case_generator',
            'needs_manual_review': api.confidence < 0.8 or api.review_status != 'approved',
            'review_comment': 'AI generated draft, manual review required before approval.',
            'enabled': True,
            'fail_on_assertion': True,
        }
        auth: Optional[Dict[str, Any]] = None
        if api.requires_auth and api.action != 'login':
            auth = {
                'actor': 'admin',
                'inject_bearer_token': True,
                'allow_refresh': True,
                'require_auth': True,
            }
        if auth:
            draft['auth'] = auth
        if api.action in {'create', 'update', 'approve', 'reject'}:
            draft['request_overrides'] = {'json_body': {}}
        return draft
