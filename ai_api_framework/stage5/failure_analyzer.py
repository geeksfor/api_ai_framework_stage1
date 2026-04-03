from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai_api_framework.stage5.ai_provider import AiProviderProtocol, RuleBasedAiProvider


class FailureAnalyzer:
    """Day24: produce structured markdown analyses for failed steps/flow steps."""

    def __init__(self, ai_provider: Optional[AiProviderProtocol] = None):
        self.ai_provider = ai_provider or RuleBasedAiProvider()

    def analyze_report(self, report_path: str = 'outputs/reports/execution_report.json', output_dir: str = 'outputs/ai') -> List[Path]:
        report = json.loads(Path(report_path).read_text(encoding='utf-8'))
        failures = self._collect_failures(report)
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        generated: List[Path] = []
        for idx, failure in enumerate(failures, start=1):
            analysis = self.ai_provider.build_failure_analysis(failure)
            path = out_dir / f"failure_analysis_{idx:02d}_{self._safe_name(failure.get('name') or 'failure')}.md"
            path.write_text(self._render_markdown(failure, analysis), encoding='utf-8')
            generated.append(path)
        return generated

    def _collect_failures(self, report: Dict[str, Any]) -> List[Dict[str, Any]]:
        failures: List[Dict[str, Any]] = []
        for step in report.get('steps', []):
            failed_assertions = [x for x in step.get('assertions', []) if not x.get('success', True)]
            if failed_assertions or int(step.get('response', {}).get('status_code') or 0) >= 400:
                failures.append({
                    'name': step.get('step_name'),
                    'record_type': 'step',
                    'status_code': step.get('response', {}).get('status_code'),
                    'assertion_error': '; '.join(str(x.get('message') or x.get('actual')) for x in failed_assertions),
                    'request': step.get('request') or {},
                    'response': step.get('response') or {},
                    'extracted': step.get('extracted') or {},
                })
        for step in report.get('flow_steps', []):
            if step.get('status') != 'failed':
                continue
            failures.append({
                'name': step.get('step_name'),
                'record_type': 'flow_step',
                'status_code': ((step.get('response') or {}).get('status_code') if isinstance(step.get('response'), dict) else None),
                'assertion_error': step.get('assertion_error'),
                'error_type': step.get('error_type'),
                'error_message': step.get('error_message'),
                'request': step.get('request') or {},
                'response': step.get('response') or {},
                'extracted': step.get('extracted') or {},
                'meta': step.get('meta') or {},
            })
        return failures

    def _render_markdown(self, failure: Dict[str, Any], analysis: Dict[str, Any]) -> str:
        lines = [
            '# Failure Analysis',
            '',
            f"- generated_at: {datetime.now().isoformat()}",
            f"- target: {failure.get('name')}",
            f"- record_type: {failure.get('record_type')}",
            f"- status_code: {failure.get('status_code')}",
            f"- category: {analysis.get('category')}",
            f"- confidence: {analysis.get('confidence')}",
            '',
            '## Probable Root Cause',
            analysis.get('probable_root_cause', 'N/A'),
            '',
            '## Next Steps',
        ]
        for step in analysis.get('next_steps', []):
            lines.append(f'- {step}')
        lines.extend([
            '',
            '## Assertion / Error',
            str(failure.get('assertion_error') or failure.get('error_message') or 'N/A'),
            '',
            '## Request Snapshot',
            '```json',
            json.dumps(failure.get('request') or {}, ensure_ascii=False, indent=2),
            '```',
            '',
            '## Response Snapshot',
            '```json',
            json.dumps(failure.get('response') or {}, ensure_ascii=False, indent=2),
            '```',
        ])
        return '\n'.join(lines)

    @staticmethod
    def _safe_name(value: str) -> str:
        return ''.join(ch if ch.isalnum() or ch in {'_', '-'} else '_' for ch in value)[:80]
