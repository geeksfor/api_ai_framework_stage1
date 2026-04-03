from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from ai_api_framework.core.client.models import HttpRequestData, HttpResponseData


class ApiAuthConfig(BaseModel):
    actor: Optional[str] = None
    auth_profile: Optional[str] = None
    inject_bearer_token: bool = True
    token_context_key: Optional[str] = None
    header_name: str = "Authorization"
    header_template: str = "Bearer {token}"
    auto_login: bool = True
    allow_refresh: bool = True
    use_cookie: bool = False
    sign_strategy: Optional[str] = None
    require_auth: bool = True


class ApiCase(BaseModel):
    api_name: str
    name: Optional[str] = None
    request_overrides: Dict[str, Any] = Field(default_factory=dict)
    extract: Dict[str, Any] = Field(default_factory=dict)
    assertions: List[Dict[str, Any]] = Field(default_factory=list)
    auth: Optional[ApiAuthConfig] = None
    tags: List[str] = Field(default_factory=list)
    review_status: str = "approved"
    confidence: Optional[float] = None
    source: Optional[str] = None
    needs_manual_review: bool = False
    review_comment: str = ""
    enabled: bool = True
    fail_on_assertion: bool = True


class FlowStep(BaseModel):
    name: str
    api: str
    actor: Optional[str] = None
    request_overrides: Dict[str, Any] = Field(default_factory=dict)
    extract: Dict[str, Any] = Field(default_factory=dict)
    assertions: List[Dict[str, Any]] = Field(default_factory=list)
    auth: Optional[ApiAuthConfig] = None
    when: Optional[str] = None
    optional: bool = False
    continue_on_fail: bool = False
    fail_fast: bool = True
    timeout_seconds: Optional[float] = None
    retry: Optional[Dict[str, Any]] = None
    on_fail: Optional[Literal['stop', 'continue']] = None
    tags: List[str] = Field(default_factory=list)


class FlowCase(BaseModel):
    flow_name: str
    description: str = ""
    tags: List[str] = Field(default_factory=list)
    review_status: str = "approved"
    confidence: Optional[float] = None
    source: Optional[str] = None
    needs_manual_review: bool = False
    review_comment: str = ""
    actors: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    steps: List[FlowStep] = Field(default_factory=list)


@dataclass
class ApiCaseExecutionResult:
    case_name: str
    api_name: str
    request_data: HttpRequestData
    response_data: HttpResponseData
    extracted: Dict[str, Any]
    assertions: List[Dict[str, Any]]
    registry_meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_name": self.case_name,
            "api_name": self.api_name,
            "request": self.request_data.model_dump(mode='json'),
            "response": self.response_data.model_dump(mode='json'),
            "extracted": self.extracted,
            "assertions": self.assertions,
            "registry_meta": self.registry_meta,
        }


@dataclass
class StepExecutionResult:
    flow_name: str
    step_name: str
    api_name: str
    status: Literal['passed', 'failed', 'skipped']
    attempts: int
    optional: bool = False
    continue_on_fail: bool = False
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    ended_at: str = field(default_factory=lambda: datetime.now().isoformat())
    duration_ms: float = 0.0
    request: Optional[Dict[str, Any]] = None
    response: Optional[Dict[str, Any]] = None
    extracted: Dict[str, Any] = field(default_factory=dict)
    assertion_error: Optional[str] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    skipped_reason: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return self.status == 'passed'

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FlowExecutionResult:
    flow_name: str
    status: Literal['passed', 'failed']
    started_at: str
    ended_at: str
    duration_ms: float
    steps: List[StepExecutionResult]
    final_context: Dict[str, Any]
    description: str = ''
    tags: List[str] = field(default_factory=list)
    stopped_on_step: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flow_name": self.flow_name,
            "status": self.status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": self.duration_ms,
            "description": self.description,
            "tags": self.tags,
            "stopped_on_step": self.stopped_on_step,
            "final_context": self.final_context,
            "steps": [step.to_dict() for step in self.steps],
        }
