from __future__ import annotations

from typing import Any, Dict

from ai_api_framework.core.utils.jsonpath_tools import extract_first


class ExtractorError(RuntimeError):
    pass


class Extractor:
    def extract(self, body: Any, rules: Dict[str, Any]) -> Dict[str, Any]:
        extracted: Dict[str, Any] = {}
        for target_name, spec in rules.items():
            if isinstance(spec, str):
                value = extract_first(body, spec)
                if value is None:
                    raise ExtractorError(f"Extraction failed for '{target_name}' with path '{spec}'")
                extracted[target_name] = value
                continue

            if isinstance(spec, dict):
                path = spec["path"]
                default = spec.get("default")
                required = spec.get("required", True)
                value = extract_first(body, path, default=default)
                if value is None and required:
                    raise ExtractorError(f"Extraction failed for '{target_name}' with path '{path}'")
                extracted[target_name] = value
                continue

            raise ExtractorError(f"Unsupported extract spec for '{target_name}': {spec}")
        return extracted
