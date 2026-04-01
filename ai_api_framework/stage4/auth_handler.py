from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage4.cookie_manager import CookieManager
from ai_api_framework.stage4.models import AccountConfig, SignProfile
from ai_api_framework.stage4.request_interceptor import RequestInterceptor
from ai_api_framework.stage4.sign_handler import SignHandler
from ai_api_framework.stage4.token_provider import TokenProvider


class AuthHandler:
    """Day16-Day20 总控：账户配置、token provider、cookie manager、签名器、request interceptor。"""

    def __init__(self, client: HttpClient, context: ContextManager, registry: ApiRegistry, extractor: Optional[Extractor] = None):
        self.cookie_manager = CookieManager(context=context)
        self.sign_handler = SignHandler()
        self.token_provider = TokenProvider(client=client, context=context, registry=registry, extractor=extractor, cookie_manager=self.cookie_manager)
        self.request_interceptor = RequestInterceptor(token_provider=self.token_provider, cookie_manager=self.cookie_manager, sign_handler=self.sign_handler)

    @classmethod
    def from_config_file(cls, config_file: str | Path, *, client: HttpClient, context: ContextManager, registry: ApiRegistry, extractor: Optional[Extractor] = None) -> 'AuthHandler':
        handler = cls(client=client, context=context, registry=registry, extractor=extractor)
        payload = yaml.safe_load(Path(config_file).read_text(encoding='utf-8')) or {}
        handler.register_accounts(payload.get('accounts') or {})
        handler.register_sign_profiles(payload.get('sign_profiles') or {})
        return handler

    def register_accounts(self, profiles: Dict[str, Dict[str, Any] | AccountConfig]) -> None:
        self.token_provider.register_accounts(profiles)

    def register_sign_profiles(self, profiles: Dict[str, Dict[str, Any] | SignProfile]) -> None:
        self.sign_handler.register_profiles(profiles)
