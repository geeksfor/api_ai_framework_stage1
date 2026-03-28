from __future__ import annotations

from ai_api_framework.core.client.models import HttpRequestData


def test_http_client_get_success(mock_transport, http_settings):
    from ai_api_framework.core.client.http_client import HttpClient

    client = HttpClient(base_url="https://example.test", http_settings=http_settings, transport=mock_transport)
    response = client.send(HttpRequestData(step_name="hello", method="GET", url="/hello"))
    assert response.status_code == 200
    assert response.body["message"] == "world"
    assert response.request_id is not None
    assert response.trace_id is not None


def test_http_client_retry_success(mock_transport, http_settings):
    from ai_api_framework.core.client.http_client import HttpClient

    client = HttpClient(base_url="https://example.test", http_settings=http_settings, transport=mock_transport)
    response = client.send(HttpRequestData(step_name="retry", method="GET", url="/retry"))
    assert response.status_code == 200
    assert response.body["message"] == "ok after retry"
