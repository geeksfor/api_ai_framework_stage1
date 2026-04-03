from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage5.assets import Stage5AssetStore
from ai_api_framework.stage5.case_generator import CaseGenerator
from ai_api_framework.stage5.flow_generator import FlowGenerator


def _write_assets(tmp_path: Path) -> tuple[str, str]:
    api_index = {
        'servers': ['https://example.test'],
        'items': [
            {'operation_id': 'login', 'method': 'POST', 'path': '/login', 'summary': 'login', 'tags': ['auth']},
            {'operation_id': 'create_user', 'method': 'POST', 'path': '/users', 'summary': 'create user', 'tags': ['user']},
            {'operation_id': 'get_user_detail', 'method': 'GET', 'path': '/users/{id}', 'summary': 'user detail', 'tags': ['user']},
            {'operation_id': 'approve_user', 'method': 'POST', 'path': '/users/{id}/approve', 'summary': 'approve user', 'tags': ['user']},
        ],
    }
    api_inferred = [
        {'api_name': 'login', 'confidence': 0.95, 'review_status': 'approved', 'action': 'login'},
        {'api_name': 'create_user', 'confidence': 0.86, 'review_status': 'approved', 'action': 'create', 'risks': ['duplicate_submission']},
        {'api_name': 'get_user_detail', 'confidence': 0.88, 'review_status': 'approved', 'action': 'detail'},
        {'api_name': 'approve_user', 'confidence': 0.83, 'review_status': 'approved', 'action': 'approve', 'risks': ['status_transition']},
    ]
    index_path = tmp_path / 'api_index.json'
    inferred_path = tmp_path / 'api_inferred.json'
    index_path.write_text(json.dumps(api_index), encoding='utf-8')
    inferred_path.write_text(json.dumps(api_inferred), encoding='utf-8')
    return str(index_path), str(inferred_path)


def test_case_generator_outputs(tmp_path: Path):
    index_path, inferred_path = _write_assets(tmp_path)
    store = Stage5AssetStore.from_files(index_path, inferred_path)
    generator = CaseGenerator(store)
    outputs = generator.generate_test_points(output_dir=str(tmp_path / 'outputs'))
    drafts = generator.generate_draft_cases(output_dir=str(tmp_path / 'drafts'))
    assert outputs['markdown'].exists()
    assert outputs['json'].exists()
    assert any(path.name == 'create_user.yaml' for path in drafts)
    content = (tmp_path / 'drafts' / 'create_user.yaml').read_text(encoding='utf-8')
    assert 'review_status: pending' in content
    assert 'source: stage5_case_generator' in content


def test_flow_generator_outputs(tmp_path: Path):
    index_path, inferred_path = _write_assets(tmp_path)
    store = Stage5AssetStore.from_files(index_path, inferred_path)
    generator = FlowGenerator(store)
    outputs = generator.generate_candidates(output_dir=str(tmp_path / 'outputs'), drafts_dir=str(tmp_path / 'flows'))
    assert outputs['json'].exists()
    data = json.loads(outputs['json'].read_text(encoding='utf-8'))
    assert data['items']
    names = [item['flow_name'] for item in data['items']]
    assert any('login' in name for name in names)
