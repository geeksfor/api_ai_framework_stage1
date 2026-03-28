'''
定义两个数据模型，用来统一描述 HTTP 请求数据 和 HTTP 响应数据。
它本身不发送请求，也不处理响应，只是负责把这些数据按固定结构装起来
'''
from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class HttpRequestData(BaseModel):
    step_name: str = "unnamed-step"
    method: str
    url: str
    headers: Dict[str, str] = Field(default_factory=dict)
    params: Dict[str, Any] = Field(default_factory=dict) # url参数查询
    json_body: Optional[Any] = None
    data: Optional[Any] = None
    files: Optional[Any] = None
    timeout: Optional[float] = None


class HttpResponseData(BaseModel):
    status_code: int
    headers: Dict[str, str]
    body: Any
    text: str
    elapsed_ms: float
    request_id: Optional[str] = None
    trace_id: Optional[str] = None
