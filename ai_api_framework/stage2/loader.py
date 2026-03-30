'''
支持本地文件
支持远程 URL
支持 JSON / YAML
原始文件缓存到 swagger/raw/
它实现了一个 Swagger/OpenAPI 文件加载器，既能读取本地文件，也能下载远程 URL，并把原始内容缓存到 swagger/raw/ 目录中。
'''
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx
import yaml


class SwaggerLoaderError(RuntimeError):
    pass


class SwaggerLoader:
    def __init__(self, raw_dir: str = "swagger/raw", verify_ssl: bool = True, timeout: float = 20.0):
        self.raw_dir = Path(raw_dir)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.verify_ssl = verify_ssl
        self.timeout = timeout

    def load(self, source: str, force_refresh: bool = False) -> Tuple[Dict[str, Any], Path]:
        if source.startswith(("http://", "https://")):
            return self.load_remote(source, force_refresh=force_refresh)
        return self.load_local(source)

    def load_local(self, path: str) -> Tuple[Dict[str, Any], Path]:
        input_path = Path(path)
        if not input_path.exists():
            raise SwaggerLoaderError(f"swagger file not found: {input_path}")
        data = self._read_file(input_path)
        saved_path = self._persist_raw(data, source_name=input_path.stem, source_hint=input_path.name)
        return data, saved_path

    def load_remote(self, url: str, force_refresh: bool = False) -> Tuple[Dict[str, Any], Path]:
        target_path = self._cache_path_for_url(url)
        if target_path.exists() and not force_refresh:
            return self._read_file(target_path), target_path

        with httpx.Client(timeout=self.timeout, verify=self.verify_ssl, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            text = response.text

        suffix = ".json"
        parsed_ct = response.headers.get("content-type", "")
        if "yaml" in parsed_ct or text.lstrip().startswith(("openapi:", "swagger:")):
            suffix = ".yaml"
        target_path = target_path.with_suffix(suffix)
        target_path.write_text(text, encoding="utf-8")
        return self._read_file(target_path), target_path

    def _cache_path_for_url(self, url: str) -> Path:
        parsed = urlparse(url)
        digest = hashlib.md5(url.encode("utf-8")).hexdigest()[:10]
        stem = (parsed.netloc + parsed.path).replace("/", "_").replace(".", "_").strip("_") or "swagger"
        return self.raw_dir / f"{stem}_{digest}.json"

    def _persist_raw(self, data: Dict[str, Any], source_name: str, source_hint: str = "") -> Path:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        suffix = ".yaml" if source_hint.endswith((".yaml", ".yml")) else ".json"
        target = self.raw_dir / f"{source_name}_{timestamp}{suffix}"
        if suffix == ".json":
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            target.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return target

    @staticmethod
    def _read_file(path: Path) -> Dict[str, Any]:
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in {".yaml", ".yml"}:
            data = yaml.safe_load(text)
        else:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = yaml.safe_load(text)
        if not isinstance(data, dict):
            raise SwaggerLoaderError(f"swagger document must be a mapping object: {path}")
        return data
