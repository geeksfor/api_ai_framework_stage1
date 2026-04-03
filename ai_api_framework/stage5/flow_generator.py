from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ai_api_framework.stage5.assets import ApiKnowledge, Stage5AssetStore


class FlowGenerator:
    """Day22-Day23: generate candidate FlowCase drafts from normalized api knowledge."""

    def __init__(self, asset_store: Stage5AssetStore):
        self.asset_store = asset_store

    def generate_candidates(self, output_dir: str = 'outputs/ai', drafts_dir: str = 'cases/drafts/flow') -> Dict[str, Path]:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        draft_dir = Path(drafts_dir)
        draft_dir.mkdir(parents=True, exist_ok=True)

        flows = self._build_candidate_flows()
        json_path = out_dir / 'flow_candidates.json'
        json_path.write_text(json.dumps({'items': flows}, ensure_ascii=False, indent=2), encoding='utf-8')

        for flow in flows:
            yaml_path = draft_dir / f"{flow['flow_name']}.yaml"
            yaml_path.write_text(yaml.safe_dump(flow, allow_unicode=True, sort_keys=False), encoding='utf-8')
        return {'json': json_path, 'drafts_dir': draft_dir}

    def _build_candidate_flows(self) -> List[Dict[str, Any]]:
        flows: List[Dict[str, Any]] = []
        login_api = next((x for x in self.asset_store.items if x.action == 'login'), None)
        query_apis = [x for x in self.asset_store.items if x.action in {'query', 'detail'}]
        if login_api and query_apis:
            target = query_apis[0]
            flows.append(self._build_login_query_flow(login_api, target))

        by_resource: Dict[str, List[ApiKnowledge]] = {}
        for api in self.asset_store.items:
            by_resource.setdefault(api.resource, []).append(api)
        for resource, apis in by_resource.items():
            create_api = next((x for x in apis if x.action == 'create'), None)
            detail_api = next((x for x in apis if x.action in {'detail', 'query'}), None)
            update_api = next((x for x in apis if x.action == 'update'), None)
            approve_api = next((x for x in apis if x.action == 'approve'), None)
            reject_api = next((x for x in apis if x.action == 'reject'), None)
            if create_api and detail_api:
                flows.append(self._build_create_flow(resource, create_api, detail_api, update_api))
            if approve_api and detail_api:
                flows.append(self._build_review_flow(resource, approve_api, detail_api, reject_api))
        return flows

    def _build_login_query_flow(self, login_api: ApiKnowledge, target: ApiKnowledge) -> Dict[str, Any]:
        return {
            'flow_name': f'candidate_{login_api.api_name}_{target.api_name}',
            'description': 'Auto-generated login + protected query flow.',
            'tags': ['draft', 'generated', 'auth'],
            'review_status': 'pending',
            'confidence': round(min(login_api.confidence, target.confidence), 2),
            'source': 'stage5_flow_generator',
            'context': {},
            'steps': [
                {
                    'name': login_api.api_name,
                    'api': login_api.api_name,
                    'assertions': [{'type': 'status_code', 'expected': 200}],
                    'extract': {'token': '$.data.token'},
                },
                {
                    'name': target.api_name,
                    'api': target.api_name,
                    'assertions': [{'type': 'status_code', 'expected': 200}],
                    'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
                },
            ],
        }

    def _build_create_flow(self, resource: str, create_api: ApiKnowledge, detail_api: ApiKnowledge, update_api: Optional[ApiKnowledge]) -> Dict[str, Any]:
        steps: List[Dict[str, Any]] = [
            {
                'name': create_api.api_name,
                'api': create_api.api_name,
                'request_overrides': {'json_body': {}},
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
            },
            {
                'name': detail_api.api_name,
                'api': detail_api.api_name,
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
            },
        ]
        if update_api:
            steps.insert(1, {
                'name': update_api.api_name,
                'api': update_api.api_name,
                'request_overrides': {'json_body': {}},
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
                'optional': True,
                'continue_on_fail': True,
            })
        return {
            'flow_name': f'candidate_{resource}_crud_flow',
            'description': f'Auto-generated create/detail flow for resource={resource}.',
            'tags': ['draft', 'generated', resource],
            'review_status': 'pending',
            'confidence': round(min(create_api.confidence, detail_api.confidence, (update_api.confidence if update_api else 0.85)), 2),
            'source': 'stage5_flow_generator',
            'context': {},
            'steps': steps,
        }

    def _build_review_flow(self, resource: str, approve_api: ApiKnowledge, detail_api: ApiKnowledge, reject_api: Optional[ApiKnowledge]) -> Dict[str, Any]:
        steps: List[Dict[str, Any]] = [
            {
                'name': approve_api.api_name,
                'api': approve_api.api_name,
                'request_overrides': {'json_body': {}},
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
            },
            {
                'name': detail_api.api_name,
                'api': detail_api.api_name,
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
            },
        ]
        if reject_api:
            steps.append({
                'name': reject_api.api_name,
                'api': reject_api.api_name,
                'request_overrides': {'json_body': {}},
                'assertions': [{'type': 'status_code', 'expected': 200}],
                'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
                'optional': True,
                'continue_on_fail': True,
            })
        return {
            'flow_name': f'candidate_{resource}_review_flow',
            'description': f'Auto-generated approve/review flow for resource={resource}.',
            'tags': ['draft', 'generated', 'review', resource],
            'review_status': 'pending',
            'confidence': round(min(approve_api.confidence, detail_api.confidence, (reject_api.confidence if reject_api else 0.84)), 2),
            'source': 'stage5_flow_generator',
            'context': {},
            'steps': steps,
        }
