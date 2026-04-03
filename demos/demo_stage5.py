from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage5.pipeline import Stage5Pipeline


def ensure_demo_report(path: str = 'outputs/reports/execution_report.json') -> None:
    report_path = Path(path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if report_path.exists():
        return
    payload = {
        'run_id': 'stage5_demo',
        'summary': {'total_steps': 2, 'failed_steps': 1, 'total_flow_steps': 1, 'failed_flow_steps': 1},
        'steps': [
            {
                'step_name': 'login',
                'assertions': [{'type': 'status_code', 'success': True}],
                'response': {'status_code': 200},
                'request': {'method': 'POST', 'url': '/login'},
                'extracted': {'token': 'demo'},
            },
            {
                'step_name': 'get_profile',
                'assertions': [{'type': 'jsonpath_equals', 'success': False, 'message': 'jsonpath $.data.user_id not found'}],
                'response': {'status_code': 200, 'body': {'code': 0, 'data': {}}},
                'request': {'method': 'GET', 'url': '/profile'},
                'extracted': {},
            },
        ],
        'flow_steps': [
            {'step_name': 'get_profile', 'status': 'failed', 'error_type': 'AssertionEngineError', 'assertion_error': 'jsonpath missing'}
        ],
    }
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def main() -> None:
    ensure_demo_report()
    pipeline = Stage5Pipeline.from_files('swagger/generated/api_index.json', 'swagger/generated/api_inferred.json')
    generation = pipeline.run_generation()
    analysis = pipeline.run_analysis('outputs/reports/execution_report.json')
    safe_generation = {k: ({ik: str(iv) for ik, iv in v.items()} if isinstance(v, dict) else v) for k, v in generation.items()}
    print(json.dumps({'generation': safe_generation, 'analysis': analysis}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
