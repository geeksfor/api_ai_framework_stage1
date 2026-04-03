from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from ai_api_framework.stage5.ai_provider import AiProviderProtocol, RuleBasedAiProvider


class ReportSummarizer:
    """Day25: summarize regression execution into markdown report."""

    def __init__(self, ai_provider: Optional[AiProviderProtocol] = None):
        self.ai_provider = ai_provider or RuleBasedAiProvider()

    def summarize(self, report_path: str = 'outputs/reports/execution_report.json', output_dir: str = 'outputs/ai') -> Path:
        report = json.loads(Path(report_path).read_text(encoding='utf-8'))
        summary = report.get('summary') or {}
        context = {
            'total_steps': summary.get('total_steps', 0),
            'failed_steps': summary.get('failed_steps', 0),
            'total_flow_steps': summary.get('total_flow_steps', 0),
            'failed_flow_steps': summary.get('failed_flow_steps', 0),
        }
        ai_summary = self.ai_provider.build_summary(context)
        failure_distribution = self._build_failure_distribution(report)

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / 'regression_summary.md'
        lines = [
            '# Regression Summary',
            '',
            f"- generated_at: {datetime.now().isoformat()}",
            f"- total_steps: {summary.get('total_steps', 0)}",
            f"- failed_steps: {summary.get('failed_steps', 0)}",
            f"- total_flow_steps: {summary.get('total_flow_steps', 0)}",
            f"- failed_flow_steps: {summary.get('failed_flow_steps', 0)}",
            f"- pass_rate: {ai_summary.get('pass_rate')}",
            f"- risk_level: {ai_summary.get('risk_level')}",
            '',
            '## Headline',
            ai_summary.get('headline', ''),
            '',
            '## Failure Distribution',
        ]
        for key, value in failure_distribution.items():
            lines.append(f'- {key}: {value}')
        lines.extend([
            '',
            '## Coverage',
            f"- step artifacts: {len(report.get('steps', []))}",
            f"- flow step artifacts: {len(report.get('flow_steps', []))}",
            '',
            '## Suggested Focus',
        ])
        if not failure_distribution:
            lines.append('- No failed step found. Focus on expanding scenario coverage.')
        else:
            top = next(iter(failure_distribution.keys()))
            lines.append(f'- Prioritize failures in category: {top}.')
        path.write_text('\n'.join(lines), encoding='utf-8')
        return path

    def _build_failure_distribution(self, report: Dict[str, Any]) -> Dict[str, int]:
        counter: Counter[str] = Counter()
        for step in report.get('steps', []):
            failed_assertions = [x for x in step.get('assertions', []) if not x.get('success', True)]
            if failed_assertions:
                counter['assertion_failure'] += 1
            status = int(step.get('response', {}).get('status_code') or 0)
            if status in (401, 403):
                counter['auth_or_permission'] += 1
            elif status >= 500:
                counter['server_error'] += 1
        for step in report.get('flow_steps', []):
            if step.get('status') == 'failed':
                error_type = str(step.get('error_type') or 'flow_failure')
                counter[error_type] += 1
        return dict(counter.most_common())
