from __future__ import annotations

import time
from copy import deepcopy
from typing import Any, Dict, Optional

from ai_api_framework.core.client.http_client import HttpClient
from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData
from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.extract.extractor import Extractor
from ai_api_framework.core.utils.jsonpath_tools import extract_first
from ai_api_framework.stage3.registry import ApiRegistry
from ai_api_framework.stage4.cookie_manager import CookieManager
from ai_api_framework.stage4.models import AccountConfig, ActorSession, TokenBundle


class AuthError(RuntimeError):
    pass


class TokenProvider:
    """Day16-Day18: 负责登录、刷新、重登、多角色 token/session 管理。"""

    def __init__(self, client: HttpClient, context: ContextManager, registry: ApiRegistry, extractor: Optional[Extractor] = None, cookie_manager: Optional[CookieManager] = None):
        self.client = client
        self.context = context
        self.registry = registry
        self.extractor = extractor or Extractor()
        self.cookie_manager = cookie_manager
        self._accounts: Dict[str, AccountConfig] = {}
        self._sessions: Dict[str, ActorSession] = {}

    def register_account(self, profile: str, config: AccountConfig | Dict[str, Any]) -> None:
        cfg = config if isinstance(config, AccountConfig) else AccountConfig.model_validate({'name': profile, **config})
        self._accounts[profile] = cfg

    def register_accounts(self, profiles: Dict[str, AccountConfig | Dict[str, Any]]) -> None:
        for name, cfg in profiles.items():
            self.register_account(name, cfg)

    def get_account(self, profile: str) -> AccountConfig:
        if profile not in self._accounts:
            raise AuthError(f'Unknown auth profile: {profile}')
        return self._accounts[profile]

    def get_session(self, profile: str) -> ActorSession:
        return self._sessions.setdefault(profile, ActorSession(actor=profile, auth_type=self.get_account(profile).auth_type))

    def ensure_authenticated(self, profile: str, force_refresh: bool = False) -> ActorSession:
        cfg = self.get_account(profile)
        session = self.get_session(profile)
        if cfg.auth_type in ('cookie', 'hybrid') and session.cookies and not force_refresh and not session.token_bundle.is_expired():
            return session
        if cfg.auth_type in ('bearer', 'hybrid'):
            token = session.token_bundle.access_token
            if force_refresh or not token:
                return self.login(profile)
            if session.token_bundle.is_expired():
                if cfg.refresh_api and session.token_bundle.refresh_token:
                    try:
                        return self.refresh(profile)
                    except Exception:
                        return self.login(profile)
                return self.login(profile)
        if cfg.auth_type == 'cookie' and not session.cookies:
            return self.login(profile)
        return session

    def login(self, profile: str) -> ActorSession:
        cfg = self.get_account(profile)
        response = self._send_auth_request(cfg.login_api, cfg.login_request_overrides, cfg)
        session = self._build_session_from_response(profile, cfg, response, is_refresh=False)
        session.last_login_at = time.time()
        self._sessions[profile] = session
        self._sync_context(profile, session)
        return session

    def refresh(self, profile: str) -> ActorSession:
        cfg = self.get_account(profile)
        if not cfg.refresh_api:
            raise AuthError(f'Profile {profile} has no refresh_api configured')
        session = self.get_session(profile)
        if not session.token_bundle.refresh_token and cfg.auth_type != 'cookie':
            raise AuthError(f'Profile {profile} has no refresh token')
        overrides = deepcopy(cfg.refresh_request_overrides)
        if session.token_bundle.refresh_token and 'json_body' not in overrides and 'data' not in overrides:
            overrides['json_body'] = {'refresh_token': session.token_bundle.refresh_token}
        response = self._send_auth_request(cfg.refresh_api, overrides, cfg)
        new_session = self._build_session_from_response(profile, cfg, response, is_refresh=True)
        new_session.last_login_at = session.last_login_at
        new_session.last_refresh_at = time.time()
        self._sessions[profile] = new_session
        self._sync_context(profile, new_session)
        return new_session

    def invalidate(self, profile: str) -> None:
        if profile in self._sessions:
            self._sessions[profile].token_bundle.access_token = None
            self._sessions[profile].token_bundle.expires_at = 0
        self.context.set(f'actors.{profile}.token', None)
        self.context.set(f'tokens.{profile}', None)

    def refresh_or_relogin(self, profile: str) -> ActorSession:
        cfg = self.get_account(profile)
        session = self.get_session(profile)
        if cfg.refresh_api and session.token_bundle.refresh_token:
            try:
                return self.refresh(profile)
            except Exception:
                return self.login(profile)
        return self.login(profile)

    def _send_auth_request(self, api_name: str, overrides: Dict[str, Any], cfg: AccountConfig) -> HttpResponseData:
        item = self.registry.get(api_name)
        payload = deepcopy(overrides or {})
        headers = self.context.render(payload.get('headers') or {})
        params = self.context.render(payload.get('params') or {})
        json_body = self.context.render(payload.get('json_body') or payload.get('json'))
        data = self.context.render(payload.get('data'))
        if json_body is None and cfg.username is not None and cfg.password is not None:
            json_body = {'username': cfg.username, 'password': cfg.password}
        request_data = HttpRequestData(
            step_name=f'auth_{api_name}',
            method=item.method,
            url=item.path,
            headers=headers,
            params=params,
            json_body=json_body,
            data=data,
            files=payload.get('files'),
            timeout=payload.get('timeout'),
        )
        response = self.client.send(request_data)
        if response.status_code >= 400:
            raise AuthError(f'Auth request failed for {api_name}: {response.status_code} {response.text}')
        return response

    def _build_session_from_response(self, profile: str, cfg: AccountConfig, response: HttpResponseData, is_refresh: bool) -> ActorSession:
        previous = self._sessions.get(profile, ActorSession(actor=profile, auth_type=cfg.auth_type))
        access_token = extract_first(response.body, cfg.token_extract_path, default=None) if cfg.token_extract_path else None
        refresh_token = extract_first(response.body, cfg.refresh_token_extract_path, default=None) if cfg.refresh_token_extract_path else previous.token_bundle.refresh_token
        expires_at = None
        if cfg.expires_at_extract_path:
            expires_at = extract_first(response.body, cfg.expires_at_extract_path, default=None)
        elif cfg.expires_in_extract_path:
            expires_in = extract_first(response.body, cfg.expires_in_extract_path, default=None)
            if expires_in is not None:
                try:
                    expires_at = time.time() + float(expires_in)
                except Exception:
                    expires_at = None
        session = ActorSession(actor=profile, auth_type=cfg.auth_type)
        session.token_bundle = TokenBundle(access_token=access_token or previous.token_bundle.access_token, refresh_token=refresh_token, expires_at=float(expires_at) if expires_at is not None else previous.token_bundle.expires_at, raw=response.body if isinstance(response.body, dict) else {'body': response.body})
        if self.cookie_manager is not None and cfg.auth_type in ('cookie', 'hybrid'):
            session.cookies = self.cookie_manager.capture_from_client(profile, self.client.client)
        else:
            session.cookies = previous.cookies
        return session

    def _sync_context(self, profile: str, session: ActorSession) -> None:
        self.context.set(f'actors.{profile}.token', session.token_bundle.access_token)
        self.context.set(f'actors.{profile}.refresh_token', session.token_bundle.refresh_token)
        self.context.set(f'actors.{profile}.expires_at', session.token_bundle.expires_at)
        self.context.set(f'actors.{profile}.cookies', session.cookies)
        self.context.set(f'tokens.{profile}', session.token_bundle.access_token)
        if profile == 'default':
            self.context.set('token', session.token_bundle.access_token)
            self.context.set('auth.token', session.token_bundle.access_token)
