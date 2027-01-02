"""Tests for configurable rate limiting on public analysis endpoints."""

from __future__ import annotations

import pytest
from fastapi import Request, Response
from fastapi.testclient import TestClient

from app import app
from backend.rate_limit import (
    RateLimitConfig,
    SlidingWindowRateLimiter,
    enforce_rate_limit,
    reset_rate_limiter,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean_rate_limiter():
    reset_rate_limiter()
    yield
    reset_rate_limiter()


def _make_request(*, client_host: str | None = "127.0.0.1", headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    scope: dict = {
        "type": "http",
        "method": "POST",
        "path": "/api/ai/explain",
        "headers": raw_headers,
    }
    if client_host is not None:
        scope["client"] = (client_host, 12345)
    return Request(scope)


def test_sliding_window_limiter_with_fake_clock():
    now = [100.0]
    limiter = SlidingWindowRateLimiter(time_fn=lambda: now[0])
    config = RateLimitConfig(enabled=True, max_requests=2, window_seconds=10)

    d1 = limiter.check("ip:1.2.3.4", config)
    assert d1.allowed is True
    assert d1.remaining == 1

    now[0] = 102.0
    d2 = limiter.check("ip:1.2.3.4", config)
    assert d2.allowed is True
    assert d2.remaining == 0

    now[0] = 103.0
    d3 = limiter.check("ip:1.2.3.4", config)
    assert d3.allowed is False
    assert d3.retry_after == 7

    # Separate client key is unaffected
    other = limiter.check("ip:5.6.7.8", config)
    assert other.allowed is True

    # After window expires for the first request (t=100 + 10 = 110), a slot opens
    now[0] = 110.5
    d4 = limiter.check("ip:1.2.3.4", config)
    assert d4.allowed is True


def test_analysis_endpoints_return_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_REQUESTS", "2")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_WINDOW_SECONDS", "30")

    payload = {"code": "def add(a, b):\n    return a + b\n", "query": "explain", "language": "python"}

    r1 = client.post("/api/ai/explain", json=payload)
    assert r1.status_code == 200
    assert r1.headers["X-RateLimit-Limit"] == "2"
    assert r1.headers["X-RateLimit-Remaining"] == "1"

    r2 = client.post(
        "/api/ai/debug",
        json={"code": "def add(a, b):\n    return a + b\n", "query": "debug", "language": "python"},
    )
    assert r2.status_code == 200
    assert r2.headers["X-RateLimit-Remaining"] == "0"

    r3 = client.post(
        "/api/ai/generate-tests",
        json={"code": "def add(a, b):\n    return a + b\n", "language": "python", "framework": "pytest"},
    )
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1
    assert r3.headers["X-RateLimit-Remaining"] == "0"
    assert "Rate limit exceeded" in r3.json()["detail"]

    # Health and root endpoints are not rate-limited
    assert client.get("/api/health").status_code == 200
    assert client.get("/").status_code == 200


def test_rate_limit_can_be_disabled_for_local_dev_and_tests(monkeypatch):
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_REQUESTS", "1")

    payload = {"code": "def f():\n    return 1\n", "query": "explain", "language": "python"}
    for _ in range(4):
        resp = client.post("/api/ai/explain", json=payload)
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" not in resp.headers


def test_unknown_client_identity_policies(monkeypatch):
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_REQUESTS", "1")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_TRUST_PROXY", "false")

    # Shared policy (default): unidentified clients share the anonymous bucket
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_UNKNOWN_CLIENT_POLICY", "shared")
    enforce_rate_limit(_make_request(client_host=None), Response())
    with pytest.raises(Exception) as exc_info:
        enforce_rate_limit(_make_request(client_host=None), Response())
    assert getattr(exc_info.value, "status_code", None) == 429

    # Allow policy: unidentified clients bypass rate limiting
    reset_rate_limiter()
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_UNKNOWN_CLIENT_POLICY", "allow")
    enforce_rate_limit(_make_request(client_host=None), Response())
    enforce_rate_limit(_make_request(client_host=None), Response())

    # Reject policy: unidentified clients are rejected immediately
    reset_rate_limiter()
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_UNKNOWN_CLIENT_POLICY", "reject")
    with pytest.raises(Exception) as reject_exc:
        enforce_rate_limit(_make_request(client_host=None), Response())
    assert getattr(reject_exc.value, "status_code", None) == 429
    assert "Client identity" in getattr(reject_exc.value, "detail", "")


def test_trust_proxy_uses_forwarded_ip_when_enabled(monkeypatch):
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_REQUESTS", "1")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("DEVFABRIC_RATE_LIMIT_TRUST_PROXY", "true")

    r1 = client.post(
        "/api/ai/explain",
        json={"code": "def a():\n    return 1\n", "query": "explain", "language": "python"},
        headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
    )
    assert r1.status_code == 200

    # Different client IP behind proxy gets its own bucket
    r2 = client.post(
        "/api/ai/explain",
        json={"code": "def a():\n    return 1\n", "query": "explain", "language": "python"},
        headers={"X-Forwarded-For": "203.0.113.20"},
    )
    assert r2.status_code == 200

    # Same IP hits the limit
    r3 = client.post(
        "/api/ai/explain",
        json={"code": "def a():\n    return 1\n", "query": "explain", "language": "python"},
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert r3.status_code == 429
