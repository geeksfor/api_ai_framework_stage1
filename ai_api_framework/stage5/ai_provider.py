from __future__ import annotations

from typing import Any, Dict, List, Protocol

from ai_api_framework.stage5.assets import ApiKnowledge


class AiProviderProtocol(Protocol):
    def build_test_points(self, api: ApiKnowledge) -> List[Dict[str, Any]]: ...
    def build_failure_analysis(self, context: Dict[str, Any]) -> Dict[str, Any]: ...
    def build_summary(self, context: Dict[str, Any]) -> Dict[str, Any]: ...


class RuleBasedAiProvider:
    """Offline-first provider for stage5. Stable in CI, replaceable by a real LLM later."""

    def build_test_points(self, api: ApiKnowledge) -> List[Dict[str, Any]]:
        points: List[Dict[str, Any]] = []
        action = api.action
        points.append({'category': 'happy_path', 'title': f'{api.api_name} returns success on valid input'})
        if action in {'create', 'update', 'submit', 'approve', 'reject', 'enable', 'disable'}:
            points.append({'category': 'validation', 'title': f'{api.api_name} rejects missing required fields'})
            points.append({'category': 'idempotency', 'title': f'{api.api_name} handles duplicate submissions safely'})
        if action in {'query', 'detail', 'export'}:
            points.append({'category': 'permission', 'title': f'{api.api_name} respects role and data scope filtering'})
        if action in {'approve', 'reject', 'enable', 'disable'}:
            points.append({'category': 'state_transition', 'title': f'{api.api_name} enforces legal status transitions'})
        if action in {'import', 'upload'}:
            points.append({'category': 'file_validation', 'title': f'{api.api_name} rejects invalid file template or corrupt content'})
        for risk in api.risks:
            points.append({'category': 'risk', 'title': f'{api.api_name} covers risk: {risk}'})
        seen = set()
        deduped: List[Dict[str, Any]] = []
        for item in points:
            key = (item['category'], item['title'])
            if key not in seen:
                deduped.append(item)
                seen.add(key)
        return deduped

    def build_failure_analysis(self, context: Dict[str, Any]) -> Dict[str, Any]:
        status_code = context.get('status_code')
        assertion_error = str(context.get('assertion_error') or '')
        error_type = str(context.get('error_type') or '')
        category = 'unknown'
        cause = 'Need manual investigation.'
        next_steps = ['Check request and response payloads.']
        confidence = 0.55
        if status_code in (401, 403):
            category = 'auth_or_permission'
            cause = 'Token/session may be expired or current actor lacks permission.'
            next_steps = ['Verify auth profile and auto-refresh config.', 'Confirm actor role and data scope.']
            confidence = 0.9
        elif status_code and int(status_code) >= 500:
            category = 'server_error'
            cause = 'Backend service returned 5xx. Possible dependency or business exception.'
            next_steps = ['Inspect server logs by request_id/trace_id.', 'Compare with last successful build.']
            confidence = 0.86
        elif 'jsonpath' in assertion_error.lower():
            category = 'response_contract_change'
            cause = 'Assertion path or response contract appears to have changed.'
            next_steps = ['Diff response schema with prior version.', 'Update assertion or coordinate API change review.']
            confidence = 0.84
        elif error_type in {'TimeoutException', 'ReadTimeout', 'ConnectTimeout'}:
            category = 'timeout_or_network'
            cause = 'Request timed out before usable response.'
            next_steps = ['Check timeout threshold.', 'Confirm downstream dependency latency.']
            confidence = 0.82
        elif assertion_error:
            category = 'assertion_failure'
            cause = 'Business assertion failed even though request returned a response.'
            next_steps = ['Inspect extracted variables and previous step output.', 'Validate test data and expected state.']
            confidence = 0.78
        return {
            'category': category,
            'probable_root_cause': cause,
            'next_steps': next_steps,
            'confidence': confidence,
        }

    def build_summary(self, context: Dict[str, Any]) -> Dict[str, Any]:
        total = int(context.get('total_steps') or 0)
        failed = int(context.get('failed_steps') or 0)
        total_flows = int(context.get('total_flow_steps') or 0)
        failed_flows = int(context.get('failed_flow_steps') or 0)
        pass_rate = 0.0 if total == 0 else round((total - failed) / total * 100, 2)
        risk = 'low'
        if failed >= 3 or failed_flows >= 2:
            risk = 'high'
        elif failed >= 1 or failed_flows >= 1:
            risk = 'medium'
        return {
            'pass_rate': pass_rate,
            'risk_level': risk,
            'headline': f'Regression run finished with {pass_rate}% step pass rate.',
        }
