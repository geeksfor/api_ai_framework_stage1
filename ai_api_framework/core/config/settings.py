'''
读取配置文件 + 读取环境变量 + 合并配置 + 用 Pydantic 校验，最终得到一个结构化的 AppSettings 配置对象。
'''
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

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


class AppSettings(BaseModel):
    app_name: str = "ai-api-framework-stage1"
    base_url: str = ""
    outputs_dir: str = "outputs"
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    http: HttpSettings = Field(default_factory=HttpSettings)

# 深度合并，override去覆盖base
def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_settings(
    app_env: str | None = None,
    env_file: str = ".env",
    config_dir: str = "config/env",
) -> AppSettings:
    # 读取 .env 文件，把里面的键值对加载为环境变量
    load_dotenv(env_file, override=False)

    current_env = app_env or os.getenv("APP_ENV", "dev")
    config_path = Path(config_dir) / f"{current_env}.yaml"

    base_config: Dict[str, Any] = {}
    if config_path.exists():
        base_config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    env_override: Dict[str, Any] = {
        "base_url": os.getenv("BASE_URL", base_config.get("base_url", "")),
        "outputs_dir": os.getenv("OUTPUTS_DIR", base_config.get("outputs_dir", "outputs")),
        "logging": {
            "level": os.getenv("LOG_LEVEL", base_config.get("logging", {}).get("level", "INFO")),
            "file_name": base_config.get("logging", {}).get("file_name", "framework.log"),
        },
        "http": {
            "timeout": float(os.getenv("DEFAULT_TIMEOUT", base_config.get("http", {}).get("timeout", 10.0))),
            "retry_attempts": int(
                os.getenv("RETRY_ATTEMPTS", base_config.get("http", {}).get("retry_attempts", 3))
            ),
            "retry_wait_seconds": float(
                os.getenv("RETRY_WAIT_SECONDS", base_config.get("http", {}).get("retry_wait_seconds", 0.2))
            ),
            "retry_statuses": base_config.get("http", {}).get("retry_statuses", [500, 502, 503, 504]),
            "default_headers": base_config.get("http", {}).get("default_headers", {}),
        },
    }

    merged = _deep_merge(base_config, env_override)
    if not merged.get("base_url"):
        merged["base_url"] = ""

    return AppSettings.model_validate(merged)
