from __future__ import annotations

from typing import Dict, Optional

import httpx

from ai_api_framework.core.context.context_manager import ContextManager


class CookieManager:
    """管理多角色 cookie/session，避免一个 httpx.Client 的 cookie 串号。"""

    def __init__(self, context: Optional[ContextManager] = None):
        self.context = context
        self._cookies_by_actor: Dict[str, Dict[str, str]] = {}

    def capture_from_client(self, actor: str, client: httpx.Client) -> Dict[str, str]:
        cookies = {name: value for name, value in client.cookies.items()}
        self._cookies_by_actor[actor] = cookies
        if self.context is not None:
            self.context.set(f'actors.{actor}.cookies', cookies)
        return cookies

    def apply_to_client(self, actor: str, client: httpx.Client) -> Dict[str, str]:
        client.cookies.clear()
        cookies = self._cookies_by_actor.get(actor, {})
        for name, value in cookies.items():
            client.cookies.set(name, value)
        return cookies

    def get_cookie_header(self, actor: str) -> Optional[str]:
        cookies = self._cookies_by_actor.get(actor, {})
        if not cookies:
            return None
        return '; '.join(f'{name}={value}' for name, value in cookies.items())

    def set_actor_cookies(self, actor: str, cookies: Dict[str, str]) -> None:
        self._cookies_by_actor[actor] = dict(cookies)
        if self.context is not None:
            self.context.set(f'actors.{actor}.cookies', dict(cookies))

    def get_actor_cookies(self, actor: str) -> Dict[str, str]:
        return dict(self._cookies_by_actor.get(actor, {}))
