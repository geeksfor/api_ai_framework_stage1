from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict


class _Model(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class ApiParameterSpec(_Model):
    name: str
    location: str = Field(alias="in")
    required: bool = False
    schema_type: Optional[str] = None
    description: str = ""
    enum: List[Any] = Field(default_factory=list)
    default: Any = None
    example: Any = None


class ApiRequestBodySpec(_Model):
    required: bool = False
    content_type: str = "application/json"
    schema_def: Dict[str, Any] = Field(default_factory=dict, alias="schema")
    example: Any = None


class ApiResponseSpec(_Model):
    status_code: str
    description: str = ""
    content_type: str = "application/json"
    schema_def: Dict[str, Any] = Field(default_factory=dict, alias="schema")
    example: Any = None


class ApiSecuritySpec(_Model):
    type: str = ""
    name: str = ""
    location: str = ""
    scheme: str = ""
    bearer_format: str = ""
    scopes: List[str] = Field(default_factory=list)


class ApiSpec(_Model):
    path: str
    method: str
    operation_id: str
    summary: str = ""
    description: str = ""
    tags: List[str] = Field(default_factory=list)
    parameters: List[ApiParameterSpec] = Field(default_factory=list)
    request_body: Optional[ApiRequestBodySpec] = None
    responses: List[ApiResponseSpec] = Field(default_factory=list)
    security: List[ApiSecuritySpec] = Field(default_factory=list)
    consumes: List[str] = Field(default_factory=list)
    produces: List[str] = Field(default_factory=list)
    deprecated: bool = False
    source_file: str = ""
    raw_operation: Dict[str, Any] = Field(default_factory=dict)

    @property
    def canonical_name(self) -> str:
        return f"{self.method.upper()} {self.path}"


class ApiIndex(_Model):
    version: str = "1.0"
    source_file: str
    source_format: Literal["swagger2", "openapi3", "unknown"] = "unknown"
    title: str = ""
    description: str = ""
    servers: List[str] = Field(default_factory=list)
    generated_at: str
    items: List[ApiSpec] = Field(default_factory=list)
