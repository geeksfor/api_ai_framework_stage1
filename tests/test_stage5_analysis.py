from __future__ import annotations

import json
from pathlib import Path

from ai_api_framework.stage5.failure_analyzer import FailureAnalyzer
from ai_api_framework.stage5.report_summarizer import ReportSummarizer


def _write_report(tmp_path: Path) -> Path:
    payload = {
        'run_id': 'demo',
        'summary': {'total_steps': 3, 'failed_steps': 1, 'total_flow_steps': 2, 'failed_flow_steps': 1},
        'steps': [
            {
                'step_name': 'login',
                'assertions': [{'type': 'status_code', 'success': True}],
                'response': {'status_code': 200},
                'request': {'method': 'POST', 'url': '/login'},
                'extracted': {},
            },
            {
                'step_name': 'get_profile',
                'assertions': [{'type': 'jsonpath_equals', 'success': False, 'message': 'jsonpath missing'}],
                'response': {'status_code': 200, 'body': {'code': 0, 'data': {}}},
                'request': {'method': 'GET', 'url': '/profile'},
                'extracted': {},
            },
        ],
        'flow_steps': [
            {'step_name': 'get_profile', 'status': 'failed', 'error_type': 'AssertionEngineError', 'assertion_error': 'jsonpath missing'}
        ],
    }
    report_path = tmp_path / 'execution_report.json'
    report_path.write_text(json.dumps(payload), encoding='utf-8')
    return report_path


def test_failure_analyzer_outputs_markdown(tmp_path: Path):
    report_path = _write_report(tmp_path)
    analyzer = FailureAnalyzer()
    paths = analyzer.analyze_report(report_path=str(report_path), output_dir=str(tmp_path / 'outputs'))
    assert paths
    content = paths[0].read_text(encoding='utf-8')
    assert 'Failure Analysis' in content


def test_report_summarizer_outputs_markdown(tmp_path: Path):
    report_path = _write_report(tmp_path)
    summarizer = ReportSummarizer()
    path = summarizer.summarize(report_path=str(report_path), output_dir=str(tmp_path / 'outputs'))
    content = path.read_text(encoding='utf-8')
    assert 'Regression Summary' in content
    assert 'pass_rate' in content
