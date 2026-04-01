from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class AccountConfig(BaseModel):
    name: str
    username: Optional[str] = None
    password: Optional[str] = None
    login_api: str
    refresh_api: Optional[str] = None
    auth_type: Literal['bearer', 'cookie', 'hybrid'] = 'bearer'
    login_request_overrides: Dict[str, Any] = Field(default_factory=dict)
    refresh_request_overrides: Dict[str, Any] = Field(default_factory=dict)
    token_extract_path: Optional[str] = '$.data.token'
    refresh_token_extract_path: Optional[str] = '$.data.refresh_token'
    expires_in_extract_path: Optional[str] = '$.data.expires_in'
    expires_at_extract_path: Optional[str] = None
    header_name: str = 'Authorization'
    header_template: str = 'Bearer {token}'
    session_cookie_names: List[str] = Field(default_factory=list)
    auto_login: bool = True
    sign_strategy: Optional[str] = None
    sign_profile: Optional[str] = None
    app_key: Optional[str] = None
    app_secret: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class SignProfile(BaseModel):
    name: str
    algorithm: Literal['hmac_sha256'] = 'hmac_sha256'
    app_key: str
    app_secret: str
    header_app_key: str = 'X-App-Key'
    header_timestamp: str = 'X-Timestamp'
    header_nonce: str = 'X-Nonce'
    header_sign: str = 'X-Sign'
    body_mode: Literal['json', 'text'] = 'json'


@dataclass
class TokenBundle:
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expires_at: Optional[float] = None
    token_type: str = 'Bearer'
    raw: Dict[str, Any] = field(default_factory=dict)

    def is_expired(self, skew_seconds: float = 5.0) -> bool:
        if self.expires_at is None:
            return False
        return time.time() + skew_seconds >= float(self.expires_at)


@dataclass
class ActorSession:
    actor: str
    auth_type: str = 'bearer'
    token_bundle: TokenBundle = field(default_factory=TokenBundle)
    cookies: Dict[str, str] = field(default_factory=dict)
    last_login_at: Optional[float] = None
    last_refresh_at: Optional[float] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def access_token(self) -> Optional[str]:
        return self.token_bundle.access_token
