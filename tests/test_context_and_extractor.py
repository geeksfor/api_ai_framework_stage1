from __future__ import annotations

from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.extract.extractor import Extractor


def test_context_set_get_and_render():
    context = ContextManager()
    context.set("token", "abc123")
    context.set("user.id", 101)

    rendered = context.render(
        {
            "headers": {"Authorization": "Bearer ${token}"},
            "params": {"user_id": "${user.id}"},
            "raw_token": "${token}",
        }
    )

    assert rendered["headers"]["Authorization"] == "Bearer abc123"
    assert rendered["params"]["user_id"] == 101
    assert rendered["raw_token"] == "abc123"


def test_extractor_extracts_values():
    extractor = Extractor()
    body = {
        "code": 0,
        "data": {
            "token": "demo-token",
            "user": {"id": 1001},
        },
    }
    extracted = extractor.extract(
        body,
        {
            "token": "$.data.token",
            "user_id": {"path": "$.data.user.id", "required": True},
        },
    )
    assert extracted["token"] == "demo-token"
    assert extracted["user_id"] == 1001
