"""Contract tests for configured OpenAI-compatible provider responses and fallbacks.

All tests run deterministically without external credentials or network access.
"""

import httpx
import pytest
from fastapi.testclient import TestClient
import socket
import app as app_module

client = TestClient(app_module.app)

SAMPLE_CODE = "def add(a, b):\n    return a + b\n"


def _mock_response(status_code: int, *, json_body=None, text_body: str | None = None) -> httpx.Response:
    request = httpx.Request("POST", "https://provider.example/v1/chat/completions")
    if json_body is not None:
        return httpx.Response(status_code, json=json_body, request=request)
    return httpx.Response(status_code, text=text_body or "", request=request)


def test_explain_uses_configured_provider_contract(monkeypatch):
    captured = {}

    def fake_post(url, *, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return _mock_response(
            200,
            json_body={
                "id": "chatcmpl-123",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "  ## Summary\nAdds `a` and `b` together.  ",
                        },
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://provider.example/v1/")
    monkeypatch.setenv("OPENAI_MODEL", "custom-model")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(
        "/api/ai/explain",
        json={"code": SAMPLE_CODE, "query": "explain", "language": "python"},
    )

    assert response.status_code == 200
    data = response.json()
    assert captured["url"] == "https://provider.example/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key-123"
    assert captured["json"]["model"] == "custom-model"
    assert any("def add" in msg["content"] for msg in captured["json"]["messages"])

    assert data["analysis"] == "## Summary\nAdds `a` and `b` together."
    assert data["metadata"]["provider"] == "openai-compatible"
    assert data["metadata"]["model"] == "custom-model"
    assert "provider_error" not in data["metadata"]


def test_generate_tests_uses_configured_provider_contract(monkeypatch):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        return _mock_response(
            200,
            json_body={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "def test_add():\n    assert add(2, 3) == 5",
                        }
                    }
                ]
            },
        )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(
        "/api/ai/generate-tests",
        json={"code": SAMPLE_CODE, "language": "python", "framework": "pytest"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["tests"] == ["def test_add():\n    assert add(2, 3) == 5"]
    assert data["metadata"]["provider"] == "openai-compatible"
    assert data["metadata"]["model"] == "gpt-test"


@pytest.mark.parametrize(
    "status_code,body",
    [
        (429, {"error": {"message": "Rate limit exceeded"}}),
        (502, {"error": {"message": "Bad gateway"}}),
    ],
)
def test_http_error_falls_back_to_local_analyzer(monkeypatch, status_code, body):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        return _mock_response(status_code, json_body=body)

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    explain_resp = client.post(
        "/api/ai/explain",
        json={"code": SAMPLE_CODE, "query": "explain", "language": "python"},
    )
    assert explain_resp.status_code == 200
    explain_data = explain_resp.json()
    assert explain_data["metadata"]["provider"] == "local-analyzer"
    assert str(status_code) in explain_data["metadata"]["provider_error"]
    assert "fell back to the local static analyzer" in explain_data["analysis"]

    tests_resp = client.post(
        "/api/ai/generate-tests",
        json={"code": SAMPLE_CODE, "language": "python", "framework": "pytest"},
    )
    assert tests_resp.status_code == 200
    tests_data = tests_resp.json()
    assert tests_data["metadata"]["provider"] == "local-analyzer"
    assert str(status_code) in tests_data["metadata"]["provider_error"]
    assert tests_data["count"] == 1
    assert "test_add_happy_path" in tests_data["tests"][0]


@pytest.mark.parametrize(
    "response_kwargs",
    [
        {"json_body": {}},
        {"json_body": {"choices": []}},
        {"json_body": {"choices": [{"message": {}}]}},
        {"json_body": {"choices": [{"message": {"content": None}}]}},
        {"text_body": "not-json"},
    ],
)
def test_malformed_provider_payload_falls_back_safely(monkeypatch, response_kwargs):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        return _mock_response(200, **response_kwargs)

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(
        "/api/ai/explain",
        json={"code": SAMPLE_CODE, "query": "explain", "language": "python"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["metadata"]["provider"] == "local-analyzer"
    assert data["metadata"]["provider_error"]


def test_empty_provider_content_falls_back_to_local_analyzer(monkeypatch):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        return _mock_response(
            200,
            json_body={"choices": [{"message": {"content": "   "}}]},
        )

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(
        "/api/ai/explain",
        json={"code": SAMPLE_CODE, "query": "explain", "language": "python"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["metadata"]["provider"] == "local-analyzer"
    assert "add" in data["analysis"]


def test_network_timeout_falls_back_to_local_analyzer(monkeypatch):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setenv("OPENAI_API_KEY", "test-key-123")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(
        "/api/ai/generate-tests",
        json={"code": SAMPLE_CODE, "language": "python", "framework": "pytest"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["metadata"]["provider"] == "local-analyzer"
    assert "timed out" in data["metadata"]["provider_error"]
    assert "test_add_happy_path" in data["tests"][0]



SECRETS = ("sk-secret-value", "url-password", "query-secret", "body-secret")


@pytest.mark.parametrize(
    "failure,category",
    [
        (httpx.ConnectTimeout, "timeout"),
        (httpx.ReadTimeout, "timeout"),
        (401, "authentication"),
        (403, "authentication"),
        (429, "rate_limit"),
        (302, "http_error"),
        (404, "http_error"),
        (500, "http_error"),
        (httpx.ConnectError, "connection"),
        (httpx.RemoteProtocolError, "connection"),
        (httpx.LocalProtocolError, "configuration"),
        (httpx.UnsupportedProtocol, "configuration"),
        (httpx.InvalidURL, "configuration"),
        (httpx.DecodingError, "invalid_response"),
        (RuntimeError, "unknown"),
    ],
)
@pytest.mark.parametrize(
    "path,payload",
    [
        ("/api/ai/explain", {"code": SAMPLE_CODE, "language": "python"}),
        ("/api/ai/generate-tests", {"code": SAMPLE_CODE, "language": "python"}),
    ],
)
def test_provider_failure_category_is_safe_and_keeps_fallback(monkeypatch, path, payload, failure, category):
    def fake_post(url, *, headers=None, json=None, timeout=None):
        if isinstance(failure, int):
            request = httpx.Request("POST", url, headers=headers)
            return httpx.Response(failure, text="body-secret", request=request)
        raise failure(f"{headers['Authorization']} {url} body-secret")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://user:url-password@provider.example/v1?key=query-secret")
    monkeypatch.setattr(app_module.httpx, "post", fake_post)

    response = client.post(path, json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["metadata"]["provider"] == "local-analyzer"
    assert data["metadata"]["provider_error_category"] == category
    assert data["metadata"]["provider_error"]
    assert not any(secret in response.text for secret in SECRETS)
    if path.endswith("generate-tests"):
        assert "test_add_happy_path" in data["tests"][0]
    else:
        assert "fell back to the local static analyzer" in data["analysis"]


@pytest.mark.parametrize(
    "api_key,base_url",
    [
        ("sk-secret-value\nsecond-line", None),
        ("sk-secret-value-\u00e9", None),
        ("sk-secret-value", "ftp://provider.example"),
        ("sk-secret-value", "http://provider.example:not-a-port"),
    ],
)
def test_real_httpx_configuration_errors_do_not_leak_the_key(monkeypatch, api_key, base_url):
    """Uses real httpx, against a local socket, to cover errors raised before any reply."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        monkeypatch.setenv("OPENAI_API_KEY", api_key)
        monkeypatch.setenv("OPENAI_BASE_URL", base_url or f"http://127.0.0.1:{server.getsockname()[1]}")

        response = client.post("/api/ai/explain", json={"code": SAMPLE_CODE})

    assert response.status_code == 200
    assert response.json()["metadata"]["provider_error_category"] == "configuration"
    assert "sk-secret-value" not in response.text
