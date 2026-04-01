from __future__ import annotations

import json
from pathlib import Path

import httpx

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.config.settings import load_settings
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.runner.api_executor import ApiExecutor
from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage4.auth_handler import AuthHandler


def build_demo_transport() -> httpx.MockTransport:
    state = {'token': 'expired-token', 'refresh_token': 'refresh-1'}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == '/login' and request.method == 'POST':
            body = json.loads(request.content.decode() or '{}')
            if body.get('username') == 'admin' and body.get('password') == 'secret':
                state['token'] = 'token-1'
                state['refresh_token'] = 'refresh-1'
                return httpx.Response(200, json={'code': 0, 'data': {'token': 'token-1', 'refresh_token': 'refresh-1', 'expires_in': 1}})
            return httpx.Response(401, json={'code': 401})
        if request.url.path == '/refresh' and request.method == 'POST':
            state['token'] = 'token-2'
            return httpx.Response(200, json={'code': 0, 'data': {'token': 'token-2', 'refresh_token': 'refresh-2', 'expires_in': 3600}})
        if request.url.path == '/profile' and request.method == 'GET':
            if request.headers.get('Authorization') != f"Bearer {state['token']}":
                return httpx.Response(401, json={'code': 401, 'message': 'unauthorized'})
            return httpx.Response(200, json={'code': 0, 'data': {'user_id': 1001, 'roles': ['admin']}})
        return httpx.Response(404, json={'code': 404})

    return httpx.MockTransport(handler)


def main() -> None:
    settings = load_settings(app_env='dev')
    transport = build_demo_transport()
    context = ContextManager()
    evidence = EvidenceWriter(outputs_dir=settings.outputs_dir)
    client = HttpClient(base_url='https://example.test', http_settings=settings.http, transport=transport)
    executor = ApiExecutor(client=client, context=context, assertion_engine=AssertionEngine(), extractor=Extractor(), evidence_writer=evidence)
    registry = ApiRegistry.from_files('swagger/generated/api_index.json')
    auth_handler = AuthHandler.from_config_file('config/auth/demo_auth.yaml', client=client, context=context, registry=registry, extractor=executor.extractor)
    runner = ApiRunner(executor=executor, registry=registry, request_interceptor=auth_handler.request_interceptor)
    auth_handler.token_provider.login('admin')
    auth_handler.token_provider.get_session('admin').token_bundle.expires_at = 0
    case = {
        'api_name': 'get_profile',
        'name': 'profile_with_auto_refresh',
        'assertions': [{'type': 'status_code', 'expected': 200}],
        'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
    }
    result = runner.run_case(runner.load_case(Path('cases/approved/api/get_profile.yaml')) if False else __import__('ai_api_framework.stage3.models', fromlist=['ApiCase']).ApiCase.model_validate(case))
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    print(f"report={evidence.finalize()} run_id={evidence.run_id}")


if __name__ == '__main__':
    main()
