from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine
from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.config.settings import HttpSettings
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.runner.api_executor import ApiExecutor
from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.models import ApiCase
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage4.auth_handler import AuthHandler


@pytest.fixture
def stage4_outputs_dir(tmp_path: Path) -> Path:
    out = tmp_path / 'outputs'
    out.mkdir(parents=True, exist_ok=True)
    return out


@pytest.fixture
def stage4_registry_paths(tmp_path: Path) -> tuple[str, str]:
    api_index = {
        'servers': ['https://example.test'],
        'items': [
            {'operation_id': 'login', 'method': 'POST', 'path': '/login', 'tags': ['auth'], 'summary': 'login', 'description': ''},
            {'operation_id': 'refresh_token', 'method': 'POST', 'path': '/refresh', 'tags': ['auth'], 'summary': 'refresh', 'description': ''},
            {'operation_id': 'get_profile', 'method': 'GET', 'path': '/profile', 'tags': ['user'], 'summary': 'profile', 'description': ''},
            {'operation_id': 'session_login', 'method': 'POST', 'path': '/session/login', 'tags': ['auth'], 'summary': 'session', 'description': ''},
            {'operation_id': 'finance_dashboard', 'method': 'GET', 'path': '/finance/dashboard', 'tags': ['finance'], 'summary': 'dashboard', 'description': ''},
            {'operation_id': 'signed_ping', 'method': 'POST', 'path': '/signed/ping', 'tags': ['signed'], 'summary': 'signed ping', 'description': ''},
        ],
    }
    api_inferred = {'items': [{'api_name': 'get_profile'}]}
    index_path = tmp_path / 'api_index.json'
    inferred_path = tmp_path / 'api_inferred.json'
    index_path.write_text(json.dumps(api_index), encoding='utf-8')
    inferred_path.write_text(json.dumps(api_inferred), encoding='utf-8')
    return str(index_path), str(inferred_path)


@pytest.fixture
def auth_config_file(tmp_path: Path) -> Path:
    payload = {
        'accounts': {
            'admin': {
                'login_api': 'login',
                'refresh_api': 'refresh_token',
                'username': 'admin',
                'password': 'secret',
                'auth_type': 'bearer',
                'token_extract_path': '$.data.token',
                'refresh_token_extract_path': '$.data.refresh_token',
                'expires_in_extract_path': '$.data.expires_in',
            },
            'finance': {
                'login_api': 'session_login',
                'username': 'finance',
                'password': 'secret',
                'auth_type': 'cookie',
            },
        },
        'sign_profiles': {
            'demo_sign': {
                'app_key': 'demo-app',
                'app_secret': 'demo-secret',
            }
        },
    }
    path = tmp_path / 'auth.yaml'
    import yaml
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding='utf-8')
    return path


@pytest.fixture
def auth_state():
    return {'token': 'token-1', 'refresh_token': 'refresh-1', 'profile_call_count': 0}


@pytest.fixture
def stage4_transport(auth_state) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == '/login' and request.method == 'POST':
            body = json.loads(request.content.decode() or '{}')
            if body.get('username') == 'admin' and body.get('password') == 'secret':
                auth_state['token'] = 'token-1'
                auth_state['refresh_token'] = 'refresh-1'
                return httpx.Response(200, json={'code': 0, 'data': {'token': 'token-1', 'refresh_token': 'refresh-1', 'expires_in': 0.01}})
        if request.url.path == '/refresh' and request.method == 'POST':
            auth_state['token'] = 'token-2'
            auth_state['refresh_token'] = 'refresh-2'
            return httpx.Response(200, json={'code': 0, 'data': {'token': 'token-2', 'refresh_token': 'refresh-2', 'expires_in': 3600}})
        if request.url.path == '/profile' and request.method == 'GET':
            auth_state['profile_call_count'] += 1
            auth = request.headers.get('Authorization')
            if auth != f"Bearer {auth_state['token']}":
                return httpx.Response(401, json={'code': 401, 'message': 'unauthorized'})
            return httpx.Response(200, json={'code': 0, 'data': {'user_id': 1001, 'roles': ['admin']}})
        if request.url.path == '/session/login' and request.method == 'POST':
            response = httpx.Response(200, json={'code': 0, 'message': 'ok'})
            response.headers['set-cookie'] = 'sid=session-123; Path=/; HttpOnly'
            return response
        if request.url.path == '/finance/dashboard' and request.method == 'GET':
            cookie = request.headers.get('cookie') or request.headers.get('Cookie')
            if cookie != 'sid=session-123':
                return httpx.Response(401, json={'code': 401})
            return httpx.Response(200, json={'code': 0, 'data': {'ok': True}})
        if request.url.path == '/signed/ping' and request.method == 'POST':
            timestamp = request.headers.get('X-Timestamp')
            nonce = request.headers.get('X-Nonce')
            sign = request.headers.get('X-Sign')
            app_key = request.headers.get('X-App-Key')
            body_text = request.content.decode() if request.content else ''
            canonical = '\\n'.join([
                request.method.upper(),
                urlsplit(str(request.url)).path,
                timestamp,
                nonce,
                hashlib.sha256(body_text.encode('utf-8')).hexdigest(),
            ])
            expected = hmac.new(b'demo-secret', canonical.encode('utf-8'), hashlib.sha256).hexdigest()
            if app_key != 'demo-app' or sign != expected:
                return httpx.Response(401, json={'code': 401, 'message': 'bad sign'})
            return httpx.Response(200, json={'code': 0, 'data': {'pong': True}})
        return httpx.Response(404, json={'code': 404})
    return httpx.MockTransport(handler)


@pytest.fixture
def auth_runner(stage4_transport, stage4_registry_paths, auth_config_file, stage4_outputs_dir):
    client = HttpClient(base_url='https://example.test', http_settings=HttpSettings(timeout=1.0, retry_attempts=1, retry_wait_seconds=0.0, retry_statuses=[500]), transport=stage4_transport)
    context = ContextManager()
    evidence = EvidenceWriter(outputs_dir=str(stage4_outputs_dir))
    executor = ApiExecutor(client=client, context=context, assertion_engine=AssertionEngine(), extractor=Extractor(), evidence_writer=evidence)
    registry = ApiRegistry.from_files(*stage4_registry_paths)
    auth_handler = AuthHandler.from_config_file(auth_config_file, client=client, context=context, registry=registry, extractor=executor.extractor)
    runner = ApiRunner(executor=executor, registry=registry, request_interceptor=auth_handler.request_interceptor)
    return runner, auth_handler, context


def test_auto_login_and_refresh_replay(auth_runner):
    runner, auth_handler, context = auth_runner
    auth_handler.token_provider.login('admin')
    auth_handler.token_provider.get_session('admin').token_bundle.expires_at = 0
    case = ApiCase.model_validate({
        'api_name': 'get_profile',
        'name': 'profile',
        'assertions': [
            {'type': 'status_code', 'expected': 200},
            {'type': 'jsonpath_equals', 'path': '$.data.user_id', 'expected': 1001},
        ],
        'auth': {'actor': 'admin', 'inject_bearer_token': True, 'allow_refresh': True},
    })
    result = runner.run_case(case)
    assert result.response_data.status_code == 200
    assert context.get('actors.admin.token') == 'token-2'


def test_cookie_session_actor(auth_runner):
    runner, auth_handler, _context = auth_runner
    case = ApiCase.model_validate({
        'api_name': 'finance_dashboard',
        'name': 'finance_dashboard',
        'assertions': [{'type': 'status_code', 'expected': 200}],
        'auth': {'actor': 'finance', 'inject_bearer_token': False, 'use_cookie': True},
    })
    result = runner.run_case(case)
    assert result.response_data.status_code == 200
    assert auth_handler.cookie_manager.get_actor_cookies('finance')['sid'] == 'session-123'


def test_sign_request(auth_runner):
    runner, _auth_handler, _context = auth_runner
    case = ApiCase.model_validate({
        'api_name': 'signed_ping',
        'name': 'signed_ping',
        'request_overrides': {'json_body': {'ping': True}},
        'assertions': [{'type': 'status_code', 'expected': 200}],
        'auth': {'require_auth': True, 'inject_bearer_token': False, 'sign_strategy': 'demo_sign', 'auto_login': False},
    })
    result = runner.run_case(case)
    assert result.response_data.status_code == 200
