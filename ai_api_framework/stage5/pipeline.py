from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from ai_api_framework.stage5.assets import Stage5AssetStore
from ai_api_framework.stage5.case_generator import CaseGenerator
from ai_api_framework.stage5.failure_analyzer import FailureAnalyzer
from ai_api_framework.stage5.flow_generator import FlowGenerator
from ai_api_framework.stage5.report_summarizer import ReportSummarizer


class Stage5Pipeline:
    """Stage5 orchestration: asset generation + failure analysis + run summary."""

    def __init__(self, asset_store: Stage5AssetStore):
        self.asset_store = asset_store
        self.case_generator = CaseGenerator(asset_store)
        self.flow_generator = FlowGenerator(asset_store)
        self.failure_analyzer = FailureAnalyzer()
        self.report_summarizer = ReportSummarizer()

    @classmethod
    def from_files(cls, api_index_path: str = 'swagger/generated/api_index.json', api_inferred_path: str = 'swagger/generated/api_inferred.json') -> 'Stage5Pipeline':
        return cls(Stage5AssetStore.from_files(api_index_path, api_inferred_path))

    def run_generation(self) -> Dict[str, object]:
        test_points = self.case_generator.generate_test_points()
        draft_cases = self.case_generator.generate_draft_cases()
        candidate_flows = self.flow_generator.generate_candidates()
        return {
            'test_points': test_points,
            'draft_cases': [str(x) for x in draft_cases],
            'candidate_flows': {k: str(v) for k, v in candidate_flows.items()},
        }

    def run_analysis(self, report_path: str = 'outputs/reports/execution_report.json') -> Dict[str, object]:
        failures = self.failure_analyzer.analyze_report(report_path=report_path)
        summary = self.report_summarizer.summarize(report_path=report_path)
        return {
            'failure_reports': [str(x) for x in failures],
            'summary_report': str(summary),
        }
