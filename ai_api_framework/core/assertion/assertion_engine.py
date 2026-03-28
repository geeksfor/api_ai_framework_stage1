'''
拿到 HTTP 响应后，根据一组断言规则，逐条校验响应是否符合预期，并返回每条断言的结果
'''
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from ai_api_framework.core.client.models import HttpResponseData
from ai_api_framework.core.utils.jsonpath_tools import extract_jsonpath


class AssertionEngineError(AssertionError):
    pass


@dataclass
class AssertionResult:
    type: str
    success: bool
    message: str
    path: Optional[str] = None
    expected: Any = None
    actual: Any = None


class AssertionEngine:
    TYPE_MAPPING = {
        "str": str,
        "int": int,
        "float": float,
        "bool": bool,
        "list": list,
        "dict": dict,
        "number": (int, float),
        "null": type(None),
    }

    def evaluate(self, response: HttpResponseData, assertions: List[Dict[str, Any]]) -> List[AssertionResult]:
        results: List[AssertionResult] = []
        for spec in assertions:
            kind = spec["type"]
            handler = getattr(self, f"_assert_{kind}", None)
            if handler is None:
                results.append(
                    AssertionResult(type=kind, success=False, message=f"Unsupported assertion type: {kind}")
                )
                continue
            results.append(handler(response, spec))
        return results

    def assert_all(self, response: HttpResponseData, assertions: List[Dict[str, Any]]) -> List[AssertionResult]:
        results = self.evaluate(response, assertions)
        failed = [x for x in results if not x.success]
        if failed:
            message = "\n".join([f"[{item.type}] {item.message}" for item in failed])
            raise AssertionEngineError(message)
        return results

    def _get_values(self, response: HttpResponseData, path: str) -> List[Any]:
        return extract_jsonpath(response.body, path)

    def _assert_status_code(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        expected = spec["expected"]
        actual = response.status_code
        success = actual == expected
        return AssertionResult(
            type="status_code",
            success=success,
            message=f"Expected status_code={expected}, actual={actual}",
            expected=expected,
            actual=actual,
        )

    def _assert_jsonpath_equals(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec["path"]
        expected = spec["expected"]
        values = self._get_values(response, path)
        actual = values[0] if values else None
        success = bool(values) and actual == expected
        return AssertionResult(
            type="jsonpath_equals",
            success=success,
            message=f"path={path}, expected={expected}, actual={actual}",
            path=path,
            expected=expected,
            actual=actual,
        )

    def _assert_jsonpath_not_empty(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec["path"]
        values = self._get_values(response, path)
        actual = values[0] if values else None
        success = bool(values) and actual not in (None, "", [], {})
        return AssertionResult(
            type="jsonpath_not_empty",
            success=success,
            message=f"path={path}, actual={actual}",
            path=path,
            actual=actual,
        )

    def _assert_jsonpath_contains(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec["path"]
        expected = spec["expected"]
        values = self._get_values(response, path)
        actual = values[0] if values else None
        success = False
        if isinstance(actual, str):
            success = expected in actual
        elif isinstance(actual, (list, tuple, set)):
            success = expected in actual
        elif isinstance(actual, dict):
            success = expected in actual or expected in actual.values()

        return AssertionResult(
            type="jsonpath_contains",
            success=success,
            message=f"path={path}, expected contains={expected}, actual={actual}",
            path=path,
            expected=expected,
            actual=actual,
        )

    def _assert_jsonpath_length(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec["path"]
        expected = spec["expected"]
        values = self._get_values(response, path)
        actual = values[0] if values else None
        actual_length = len(actual) if hasattr(actual, "__len__") else None

        success = False
        if isinstance(expected, int):
            success = actual_length == expected
        elif isinstance(expected, dict):
            success = True
            if "eq" in expected:
                success = success and actual_length == expected["eq"]
            if "ge" in expected:
                success = success and actual_length >= expected["ge"]
            if "le" in expected:
                success = success and actual_length <= expected["le"]

        return AssertionResult(
            type="jsonpath_length",
            success=success,
            message=f"path={path}, expected={expected}, actual_length={actual_length}",
            path=path,
            expected=expected,
            actual=actual_length,
        )

    def _assert_jsonpath_type(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec["path"]
        expected = spec["expected"]
        values = self._get_values(response, path)
        actual = values[0] if values else None
        expected_type = self.TYPE_MAPPING.get(expected)

        success = expected_type is not None and isinstance(actual, expected_type)
        return AssertionResult(
            type="jsonpath_type",
            success=success,
            message=f"path={path}, expected_type={expected}, actual_type={type(actual).__name__}",
            path=path,
            expected=expected,
            actual=type(actual).__name__,
        )

    def _assert_schema_required(self, response: HttpResponseData, spec: Dict[str, Any]) -> AssertionResult:
        path = spec.get("path", "$")
        expected = spec["expected"]
        values = self._get_values(response, path)
        actual = values[0] if values else None

        errors: List[str] = []
        self._validate_schema(actual, expected, errors, prefix=path)
        success = len(errors) == 0
        message = "schema ok" if success else "; ".join(errors)
        return AssertionResult(
            type="schema_required",
            success=success,
            message=message,
            path=path,
            expected=expected,
            actual=actual,
        )

    def _validate_schema(self, data: Any, schema: Dict[str, Any], errors: List[str], prefix: str) -> None:
        if data is None:
            errors.append(f"{prefix}: target data is None")
            return

        required = schema.get("required", [])
        properties = schema.get("properties", {})

        if required and not isinstance(data, dict):
            errors.append(f"{prefix}: expected dict for required fields, got {type(data).__name__}")
            return

        for field in required:
            if field not in data:
                errors.append(f"{prefix}.{field}: missing required field")

        for field, field_rule in properties.items():
            if field not in data:
                continue
            value = data[field]

            if isinstance(field_rule, str):
                expected_type = self.TYPE_MAPPING.get(field_rule)
                if expected_type is None:
                    errors.append(f"{prefix}.{field}: unsupported schema type {field_rule}")
                    continue
                if not isinstance(value, expected_type):
                    errors.append(
                        f"{prefix}.{field}: expected {field_rule}, got {type(value).__name__}"
                    )
            elif isinstance(field_rule, dict):
                self._validate_schema(value, field_rule, errors, f"{prefix}.{field}")
