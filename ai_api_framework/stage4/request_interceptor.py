from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, Optional

from ai_api_framework.core.assertion.assertion_engine import AssertionEngineError
from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData
from ai_api_framework.core.utils.serialization import make_json_safe
from ai_api_framework.stage3.models import ApiAuthConfig, ApiCase
from ai_api_framework.stage3.registry import ApiRegistryItem
from ai_api_framework.stage4.cookie_manager import CookieManager
from ai_api_framework.stage4.sign_handler import SignHandler
from ai_api_framework.stage4.token_provider import TokenProvider


class RequestInterceptor:
    """请求前拦截：自动登录/注入 token/cookie/签名；401/403 后刷新并重放。"""

    def __init__(self, token_provider: Optional[TokenProvider] = None, cookie_manager: Optional[CookieManager] = None, sign_handler: Optional[SignHandler] = None):
        self.token_provider = token_provider
        self.cookie_manager = cookie_manager
        self.sign_handler = sign_handler

    def should_manage(self, case: ApiCase) -> bool:
        auth = case.auth
        return bool(auth and auth.require_auth)

    def may_retry_on_auth_failure(self, case: ApiCase) -> bool:
        auth = case.auth
        return bool(auth and auth.require_auth and auth.allow_refresh and self.token_provider is not None)

    def profile_for(self, auth: Optional[ApiAuthConfig]) -> str:
        if not auth:
            return 'default'
        return auth.auth_profile or auth.actor or 'default'

    def before_request(self, request_data: HttpRequestData, case: ApiCase, item: Optional[ApiRegistryItem] = None) -> HttpRequestData:
        auth = case.auth
        if not auth:
            return request_data
        profile = self.profile_for(auth)
        headers = dict(request_data.headers)
        updated = request_data
        if self.token_provider is not None and auth.auto_login and (auth.inject_bearer_token or auth.use_cookie):
            session = self.token_provider.ensure_authenticated(profile)
            if auth.inject_bearer_token and session.access_token and not headers.get(auth.header_name):
                headers[auth.header_name] = auth.header_template.format(token=session.access_token)
            updated = HttpRequestData(**{**updated.model_dump(), 'headers': headers})
            if auth.use_cookie and self.cookie_manager is not None:
                self.cookie_manager.apply_to_client(profile, self.token_provider.client.client)
        elif headers:
            updated = HttpRequestData(**{**updated.model_dump(), 'headers': headers})
        if auth.sign_strategy and self.sign_handler is not None:
            updated = self.sign_handler.apply(updated, auth.sign_strategy)
        return updated

    def after_response(self, case: ApiCase, response: HttpResponseData) -> None:
        auth = case.auth
        if not auth or not auth.use_cookie or self.cookie_manager is None or self.token_provider is None:
            return
        profile = self.profile_for(auth)
        self.cookie_manager.capture_from_client(profile, self.token_provider.client.client)

    def on_auth_failure(self, request_data: HttpRequestData, case: ApiCase, response: HttpResponseData) -> Optional[HttpRequestData]:
        if response.status_code not in (401, 403) or self.token_provider is None:
            return None
        auth = case.auth
        if not auth:
            return None
        profile = self.profile_for(auth)
        self.token_provider.refresh_or_relogin(profile)
        return self.before_request(request_data, case)

    def finalize(self, case: ApiCase, request_data: HttpRequestData, response: HttpResponseData, assertion_results: list, extracted: Dict[str, Any]) -> None:
        self.after_response(case, response)
