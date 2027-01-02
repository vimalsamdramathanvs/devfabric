"""Exercise configuration at startup without changing the shared test app."""

import runpy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_PATH = Path(__file__).resolve().parents[2] / "app.py"


@pytest.fixture
def load_app(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setattr("dotenv.load_dotenv", lambda: None)

    def load(limit=None):
        if limit is None:
            monkeypatch.delenv("DEVFABRIC_MAX_CODE_LENGTH", raising=False)
        else:
            monkeypatch.setenv("DEVFABRIC_MAX_CODE_LENGTH", limit)
        return runpy.run_path(str(APP_PATH))

    return load


def test_default_code_limit(load_app):
    assert load_app()["MAX_CODE_LENGTH"] == 50_000


@pytest.mark.parametrize("limit", ["", "0", "-1", "2.5", "two", "1_000"])
def test_bad_limit_stops_startup(load_app, limit):
    with pytest.raises(ValueError, match="DEVFABRIC_MAX_CODE_LENGTH"):
        load_app(limit)


@pytest.mark.parametrize("endpoint", ["explain", "debug", "generate-tests"])
def test_configured_limit_is_inclusive(load_app, endpoint):
    with TestClient(load_app("5")["app"]) as client:
        url = f"/api/ai/{endpoint}"
        assert client.post(url, json={"code": "x = 1"}).status_code == 200
        response = client.post(url, json={"code": "x = 12"})
        assert response.status_code == 422
        assert "5 characters" in response.json()["detail"][0]["msg"]
