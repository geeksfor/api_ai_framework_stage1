from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class LoggingSettings(BaseModel):
    level: str = "INFO"
    file_name: str = "framework.log"


class HttpSettings(BaseModel):
    timeout: float = 10.0
    retry_attempts: int = 3
    retry_wait_seconds: float = 0.2
    retry_statuses: List[int] = Field(default_factory=lambda: [500, 502, 503, 504])
    default_headers: Dict[str, str] = Field(default_factory=dict)


class LlmSettings(BaseModel):
    provider: str = "rule_based"
    model: str = "mock-semantic-v1"
    base_url: str = ""
    api_key: str = ""
    timeout: float = 30.0
    temperature: float = 0.1
    max_tokens: int = 1200


class SwaggerSettings(BaseModel):
    raw_dir: str = "swagger/raw"
    generated_dir: str = "swagger/generated"
    cache_enabled: bool = True
    verify_ssl: bool = True


class AppSettings(BaseModel):
    app_name: str = "ai-api-framework-stage2"
    base_url: str = ""
    outputs_dir: str = "outputs"
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    http: HttpSettings = Field(default_factory=HttpSettings)
    llm: LlmSettings = Field(default_factory=LlmSettings)
    swagger: SwaggerSettings = Field(default_factory=SwaggerSettings)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged



def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default



def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default



def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}



def load_settings(
    app_env: Optional[str] = None,
    env_file: str = ".env",
    config_dir: str = "config/env",
) -> AppSettings:
    load_dotenv(env_file, override=False)

    current_env = app_env or os.getenv("APP_ENV", "dev")
    config_path = Path(config_dir) / f"{current_env}.yaml"

    base_config: Dict[str, Any] = {}
    if config_path.exists():
        base_config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    merged = _deep_merge(
        base_config,
        {
            "app_name": os.getenv("APP_NAME", base_config.get("app_name", "ai-api-framework-stage2")),
            "base_url": os.getenv("BASE_URL", base_config.get("base_url", "")),
            "outputs_dir": os.getenv("OUTPUTS_DIR", base_config.get("outputs_dir", "outputs")),
            "logging": {
                "level": os.getenv("LOG_LEVEL", base_config.get("logging", {}).get("level", "INFO")),
                "file_name": os.getenv("LOG_FILE_NAME", base_config.get("logging", {}).get("file_name", "framework.log")),
            },
            "http": {
                "timeout": _env_float("DEFAULT_TIMEOUT", base_config.get("http", {}).get("timeout", 10.0)),
                "retry_attempts": _env_int("RETRY_ATTEMPTS", base_config.get("http", {}).get("retry_attempts", 3)),
                "retry_wait_seconds": _env_float(
                    "RETRY_WAIT_SECONDS", base_config.get("http", {}).get("retry_wait_seconds", 0.2)
                ),
                "retry_statuses": base_config.get("http", {}).get("retry_statuses", [500, 502, 503, 504]),
                "default_headers": base_config.get("http", {}).get("default_headers", {}),
            },
            "llm": {
                "provider": os.getenv("LLM_PROVIDER", base_config.get("llm", {}).get("provider", "rule_based")),
                "model": os.getenv("LLM_MODEL", base_config.get("llm", {}).get("model", "mock-semantic-v1")),
                "base_url": os.getenv("LLM_BASE_URL", base_config.get("llm", {}).get("base_url", "")),
                "api_key": os.getenv("LLM_API_KEY", base_config.get("llm", {}).get("api_key", "")),
                "timeout": _env_float("LLM_TIMEOUT", base_config.get("llm", {}).get("timeout", 30.0)),
                "temperature": _env_float("LLM_TEMPERATURE", base_config.get("llm", {}).get("temperature", 0.1)),
                "max_tokens": _env_int("LLM_MAX_TOKENS", base_config.get("llm", {}).get("max_tokens", 1200)),
            },
            "swagger": {
                "raw_dir": os.getenv("SWAGGER_RAW_DIR", base_config.get("swagger", {}).get("raw_dir", "swagger/raw")),
                "generated_dir": os.getenv(
                    "SWAGGER_GENERATED_DIR", base_config.get("swagger", {}).get("generated_dir", "swagger/generated")
                ),
                "cache_enabled": _env_bool(
                    "SWAGGER_CACHE_ENABLED", base_config.get("swagger", {}).get("cache_enabled", True)
                ),
                "verify_ssl": _env_bool("SWAGGER_VERIFY_SSL", base_config.get("swagger", {}).get("verify_ssl", True)),
            },
        },
    )
    return AppSettings.model_validate(merged)
