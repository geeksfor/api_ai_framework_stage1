from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from typing import Dict
from urllib.parse import urlsplit

from ai_api_framework.core.client.models import HttpRequestData
from ai_api_framework.stage4.models import SignProfile


class SignHandler:
    def __init__(self):
        self._profiles: Dict[str, SignProfile] = {}

    def register_profile(self, profile: SignProfile) -> None:
        self._profiles[profile.name] = profile

    def register_profiles(self, profiles: Dict[str, SignProfile | Dict]) -> None:
        for name, item in profiles.items():
            if isinstance(item, SignProfile):
                self._profiles[name] = item
            else:
                self._profiles[name] = SignProfile.model_validate({'name': name, **item})

    def apply(self, request_data: HttpRequestData, profile_name: str) -> HttpRequestData:
        profile = self._profiles[profile_name]
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(8)
        body_text = ''
        if request_data.json_body is not None:
            body_text = json.dumps(request_data.json_body, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        elif request_data.data is not None:
            body_text = str(request_data.data)
        path = urlsplit(request_data.url).path or request_data.url
        canonical = '\\n'.join([
            request_data.method.upper(),
            path,
            timestamp,
            nonce,
            hashlib.sha256(body_text.encode('utf-8')).hexdigest(),
        ])
        sign = hmac.new(profile.app_secret.encode('utf-8'), canonical.encode('utf-8'), hashlib.sha256).hexdigest()
        headers = dict(request_data.headers)
        headers.setdefault(profile.header_app_key, profile.app_key)
        headers[profile.header_timestamp] = timestamp
        headers[profile.header_nonce] = nonce
        headers[profile.header_sign] = sign
        return HttpRequestData(
            step_name=request_data.step_name,
            method=request_data.method,
            url=request_data.url,
            headers=headers,
            params=request_data.params,
            json_body=request_data.json_body,
            data=request_data.data,
            files=request_data.files,
            timeout=request_data.timeout,
        )
