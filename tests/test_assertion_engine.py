from __future__ import annotations

import pytest

from ai_api_framework.core.assertion.assertion_engine import AssertionEngine, AssertionEngineError
from ai_api_framework.core.client.models import HttpResponseData


@pytest.fixture
def response_data() -> HttpResponseData:
    return HttpResponseData(
        status_code=200,
        headers={"content-type": "application/json"},
        body={
            "code": 0,
            "data": {
                "id": 1,
                "name": "alice",
                "tags": ["qa", "api"],
                "meta": {"created_at": "2026-03-28T00:00:00"},
            },
        },
        text='{"code":0}',
        elapsed_ms=12.3,
    )


def test_status_code_assertion(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(response_data, [{"type": "status_code", "expected": 200}])
    assert results[0].success is True


def test_jsonpath_equals(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [{"type": "jsonpath_equals", "path": "$.data.name", "expected": "alice"}],
    )
    assert results[0].success is True


def test_jsonpath_not_empty(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [{"type": "jsonpath_not_empty", "path": "$.data.meta.created_at"}],
    )
    assert results[0].success is True


def test_jsonpath_contains(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [{"type": "jsonpath_contains", "path": "$.data.tags", "expected": "qa"}],
    )
    assert results[0].success is True


def test_jsonpath_length(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [{"type": "jsonpath_length", "path": "$.data.tags", "expected": 2}],
    )
    assert results[0].success is True


def test_jsonpath_type(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [{"type": "jsonpath_type", "path": "$.data.id", "expected": "int"}],
    )
    assert results[0].success is True


def test_schema_required(response_data):
    engine = AssertionEngine()
    results = engine.assert_all(
        response_data,
        [
            {
                "type": "schema_required",
                "path": "$.data",
                "expected": {
                    "required": ["id", "name", "meta"],
                    "properties": {
                        "id": "int",
                        "name": "str",
                        "tags": "list",
                        "meta": {
                            "required": ["created_at"],
                            "properties": {"created_at": "str"},
                        },
                    },
                },
            }
        ],
    )
    assert results[0].success is True


def test_assertion_failure_raises(response_data):
    engine = AssertionEngine()
    with pytest.raises(AssertionEngineError):
        engine.assert_all(
            response_data,
            [{"type": "jsonpath_equals", "path": "$.data.name", "expected": "bob"}],
        )
