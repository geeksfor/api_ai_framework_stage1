'''
接收一个统一的请求对象 HttpRequestData
自动补充请求头
发起 HTTP 请求
解析响应内容
记录请求/响应日志
按配置对部分异常和状态码进行重试
最终返回统一的响应对象 HttpResponseData
'''
from __future__ import annotations

import time
import uuid
from typing import Any, Dict, Optional

import httpx
from loguru import logger
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData
from ai_api_framework.core.config.settings import HttpSettings
from ai_api_framework.core.utils.serialization import make_json_safe


class HttpClientError(RuntimeError):
    pass


class RetryableStatusError(HttpClientError):
    def __init__(self, status_code: int, response_text: str):
        self.status_code = status_code
        self.response_text = response_text
        super().__init__(f"Retryable response status: {status_code}")


class HttpClient:
    def __init__(
        self,
        base_url: str = "",
        http_settings: HttpSettings | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.http_settings = http_settings or HttpSettings()
        self.client = httpx.Client(
            base_url=self.base_url,
            transport=transport,
            timeout=self.http_settings.timeout,
            follow_redirects=True,
        )

    def _normalize_url(self, url: str) -> str:
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if not url.startswith("/"):
            url = f"/{url}"
        return url

    def _prepare_headers(self, headers: Optional[Dict[str, str]]) -> Dict[str, str]:
        merged = dict(self.http_settings.default_headers)
        if headers:
            merged.update(headers)

        merged.setdefault("X-Request-ID", str(uuid.uuid4()))
        merged.setdefault("X-Trace-ID", str(uuid.uuid4()))
        return merged

    def _parse_response_body(self, response: httpx.Response) -> Any:
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type.lower():
            try:
                return response.json()
            except ValueError:
                return response.text
        try:
            return response.json()
        except ValueError:
            return response.text

    # 这个方法返回一个 tenacity.retry(...) 装饰器，用来给真正发请求的函数加上“失败重试”能力。
    def _build_retry_decorator(self):
        return retry(
            reraise=True,
            stop=stop_after_attempt(self.http_settings.retry_attempts),
            wait=wait_fixed(self.http_settings.retry_wait_seconds),
            retry=retry_if_exception_type((httpx.TimeoutException, httpx.TransportError, RetryableStatusError)),
        )

    def send(self, request_data: HttpRequestData) -> HttpResponseData:
        request_headers = self._prepare_headers(request_data.headers)
        url = self._normalize_url(request_data.url)

        @self._build_retry_decorator()
        def _do_send() -> HttpResponseData:
            started = time.perf_counter()
            logger.info(
                "HTTP Request | step={} method={} url={} headers={} params={} json={} data={}",
                request_data.step_name,
                request_data.method.upper(),
                url,
                make_json_safe(request_headers),
                make_json_safe(request_data.params),
                make_json_safe(request_data.json_body),
                make_json_safe(request_data.data),
            )

            response = self.client.request(
                method=request_data.method.upper(),
                url=url,
                headers=request_headers,
                params=request_data.params or None,
                json=request_data.json_body,
                data=request_data.data,
                files=request_data.files,
                timeout=request_data.timeout or self.http_settings.timeout,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000
            body = self._parse_response_body(response)

            logger.info(
                "HTTP Response | step={} status={} elapsed_ms={:.2f} body={}",
                request_data.step_name,
                response.status_code,
                elapsed_ms,
                make_json_safe(body),
            )

            if response.status_code in self.http_settings.retry_statuses:
                raise RetryableStatusError(response.status_code, response.text)

            return HttpResponseData(
                status_code=response.status_code,
                headers=dict(response.headers),
                body=body,
                text=response.text,
                elapsed_ms=elapsed_ms,
                request_id=request_headers.get("X-Request-ID"),
                trace_id=request_headers.get("X-Trace-ID"),
            )

        return _do_send()

    def close(self):
        self.client.close()
