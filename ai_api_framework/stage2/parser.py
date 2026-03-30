from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ai_api_framework.stage2.spec_models import (
    ApiIndex,
    ApiParameterSpec,
    ApiRequestBodySpec,
    ApiResponseSpec,
    ApiSecuritySpec,
    ApiSpec,
)

_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}


class SwaggerParserError(RuntimeError):
    pass


class SwaggerParser:
    def parse(self, document: Dict[str, Any], source_file: str = "") -> ApiIndex:
        format_name = self._detect_format(document)
        if format_name == "unknown":
            raise SwaggerParserError("unsupported swagger/openapi document")

        items: List[ApiSpec] = []
        paths = document.get("paths", {}) or {}
        for path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue
            for method, operation in path_item.items():
                if method.lower() not in _HTTP_METHODS or not isinstance(operation, dict):
                    continue
                items.append(self._parse_operation(document, path, method.lower(), path_item, operation, source_file))

        info = document.get("info", {}) or {}
        return ApiIndex(
            source_file=source_file,
            source_format=format_name,
            title=info.get("title", ""),
            description=info.get("description", ""),
            servers=self._extract_servers(document, format_name),
            generated_at=datetime.now(timezone.utc).isoformat(),
            items=items,
        )

    def dump_index(self, index: ApiIndex, output_path: str) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(index.model_dump_json(indent=2), encoding="utf-8")
        return path

    def _parse_operation(
        self,
        document: Dict[str, Any],
        path: str,
        method: str,
        path_item: Dict[str, Any],
        operation: Dict[str, Any],
        source_file: str,
    ) -> ApiSpec:
        parameters = self._parse_parameters(document, (path_item.get("parameters") or []) + (operation.get("parameters") or []))
        request_body = self._parse_request_body(document, operation)
        responses = self._parse_responses(document, operation.get("responses", {}))
        security = self._parse_security(document, operation.get("security"))
        operation_id = operation.get("operationId") or self._build_operation_id(method, path)
        consumes = operation.get("consumes") or document.get("consumes") or []
        produces = operation.get("produces") or document.get("produces") or []

        return ApiSpec(
            path=path,
            method=method,
            operation_id=operation_id,
            summary=operation.get("summary", ""),
            description=operation.get("description", ""),
            tags=operation.get("tags", []) or [],
            parameters=parameters,
            request_body=request_body,
            responses=responses,
            security=security,
            consumes=consumes,
            produces=produces,
            deprecated=bool(operation.get("deprecated", False)),
            source_file=source_file,
            raw_operation=operation,
        )

    def _parse_parameters(self, document: Dict[str, Any], params: List[Dict[str, Any]]) -> List[ApiParameterSpec]:
        result: List[ApiParameterSpec] = []
        seen: set[tuple[str, str]] = set()
        for item in params:
            resolved = self._resolve_ref(document, item)
            if not isinstance(resolved, dict):
                continue
            key = (resolved.get("name", ""), resolved.get("in", ""))
            if key in seen:
                continue
            seen.add(key)

            schema = resolved.get("schema", {}) or {}
            result.append(
                ApiParameterSpec(
                    name=resolved.get("name", ""),
                    **{"in": resolved.get("in", "")},
                    required=bool(resolved.get("required", False)),
                    schema_type=resolved.get("type") or schema.get("type") or self._infer_schema_type(schema),
                    description=resolved.get("description", ""),
                    enum=resolved.get("enum", []) or schema.get("enum", []) or [],
                    default=resolved.get("default"),
                    example=resolved.get("example") or schema.get("example"),
                )
            )
        return result

    def _parse_request_body(self, document: Dict[str, Any], operation: Dict[str, Any]) -> Optional[ApiRequestBodySpec]:
        if "requestBody" in operation:
            rb = self._resolve_ref(document, operation["requestBody"])
            content = rb.get("content", {}) or {}
            if not content:
                return ApiRequestBodySpec(required=bool(rb.get("required", False)))
            content_type, media = next(iter(content.items()))
            media = self._resolve_ref(document, media)
            schema = self._resolve_schema(document, media.get("schema", {}))
            return ApiRequestBodySpec(
                required=bool(rb.get("required", False)),
                content_type=content_type,
                schema=schema,
                example=media.get("example") or self._extract_example(media),
            )

        body_candidates = [p for p in operation.get("parameters", []) if isinstance(p, dict)]
        for param in body_candidates:
            resolved = self._resolve_ref(document, param)
            if resolved.get("in") != "body":
                continue
            schema = self._resolve_schema(document, resolved.get("schema", {}))
            return ApiRequestBodySpec(
                required=bool(resolved.get("required", False)),
                content_type="application/json",
                schema=schema,
                example=resolved.get("example") or self._extract_example(resolved),
            )
        return None

    def _parse_responses(self, document: Dict[str, Any], responses: Dict[str, Any]) -> List[ApiResponseSpec]:
        result: List[ApiResponseSpec] = []
        for code, raw in responses.items():
            response = self._resolve_ref(document, raw)
            content_type = "application/json"
            schema: Dict[str, Any] = {}
            example = None
            if "content" in response:
                content = response.get("content", {}) or {}
                if content:
                    content_type, media = next(iter(content.items()))
                    media = self._resolve_ref(document, media)
                    schema = self._resolve_schema(document, media.get("schema", {}))
                    example = media.get("example") or self._extract_example(media)
            elif "schema" in response:
                schema = self._resolve_schema(document, response.get("schema", {}))
                example = response.get("examples") or self._extract_example(response)

            result.append(
                ApiResponseSpec(
                    status_code=str(code),
                    description=response.get("description", ""),
                    content_type=content_type,
                    schema=schema,
                    example=example,
                )
            )
        return result

    def _parse_security(self, document: Dict[str, Any], operation_security: Optional[List[Dict[str, Any]]]) -> List[ApiSecuritySpec]:
        schemes = {}
        schemes.update(document.get("securityDefinitions", {}) or {})
        components = document.get("components", {}) or {}
        schemes.update(components.get("securitySchemes", {}) or {})

        security_requirements = operation_security if operation_security is not None else document.get("security", [])
        result: List[ApiSecuritySpec] = []
        for req in security_requirements or []:
            for scheme_name, scopes in req.items():
                scheme = self._resolve_ref(document, schemes.get(scheme_name, {}))
                result.append(
                    ApiSecuritySpec(
                        type=scheme.get("type", ""),
                        name=scheme.get("name", scheme_name),
                        location=scheme.get("in", ""),
                        scheme=scheme.get("scheme", ""),
                        bearer_format=scheme.get("bearerFormat", ""),
                        scopes=list(scopes or []),
                    )
                )
        return result

    def _resolve_schema(self, document: Dict[str, Any], schema: Dict[str, Any]) -> Dict[str, Any]:
        resolved = self._resolve_ref(document, schema)
        if not isinstance(resolved, dict):
            return {}
        output: Dict[str, Any] = {}
        for key, value in resolved.items():
            if key == "properties" and isinstance(value, dict):
                output[key] = {k: self._resolve_schema(document, v) if isinstance(v, dict) else v for k, v in value.items()}
            elif key == "items" and isinstance(value, dict):
                output[key] = self._resolve_schema(document, value)
            elif key in {"allOf", "oneOf", "anyOf"} and isinstance(value, list):
                output[key] = [self._resolve_schema(document, item) if isinstance(item, dict) else item for item in value]
            else:
                output[key] = value
        return output

    def _resolve_ref(self, document: Dict[str, Any], obj: Any) -> Any:
        if not isinstance(obj, dict) or "$ref" not in obj:
            return obj
        ref = obj["$ref"]
        if not ref.startswith("#/"):
            return obj
        current: Any = document
        for token in ref[2:].split("/"):
            if not isinstance(current, dict):
                return obj
            current = current.get(token)
        return self._resolve_ref(document, current)

    @staticmethod
    def _detect_format(document: Dict[str, Any]) -> str:
        if "swagger" in document:
            return "swagger2"
        if "openapi" in document:
            return "openapi3"
        return "unknown"

    @staticmethod
    def _extract_servers(document: Dict[str, Any], format_name: str) -> List[str]:
        if format_name == "openapi3":
            return [item.get("url", "") for item in (document.get("servers", []) or []) if isinstance(item, dict)]
        host = document.get("host")
        base_path = document.get("basePath", "")
        schemes = document.get("schemes", []) or ["https"]
        if host:
            return [f"{scheme}://{host}{base_path}" for scheme in schemes]
        return []

    @staticmethod
    def _infer_schema_type(schema: Dict[str, Any]) -> Optional[str]:
        if not isinstance(schema, dict):
            return None
        return schema.get("type")

    @staticmethod
    def _extract_example(obj: Dict[str, Any]) -> Any:
        examples = obj.get("examples")
        if isinstance(examples, dict) and examples:
            return next(iter(examples.values()))
        return None

    @staticmethod
    def _build_operation_id(method: str, path: str) -> str:
        cleaned = path.strip("/").replace("/", "_").replace("{", "").replace("}", "") or "root"
        return f"{method.lower()}_{cleaned}"
