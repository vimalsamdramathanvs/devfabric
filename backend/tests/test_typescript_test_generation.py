"""Tests and fixtures for TypeScript class method discovery in test generation."""

import pytest
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


@pytest.fixture
def ts_service_class_fixture() -> str:
    """TypeScript class with constructor parameter properties, access modifiers, and typed methods."""
    return """
export class UserService {
  private readonly cache = new Map<string, string>();

  constructor(
    private readonly baseUrl: string,
    public timeoutMs: number = 3000,
  ) {}

  public getUser(id: string, includeRoles?: boolean): { id: string; active: boolean } {
    if (!id) {
      return { id: "", active: false };
    }
    return { id, active: Boolean(includeRoles) };
  }

  async fetchProfile<T>(userId: string): Promise<T | null> {
    const res = await fetch(`${this.baseUrl}/users/${userId}`);
    if (!res.ok) {
      return null;
    }
    return (await res.json()) as T;
  }

  public static createDefault(): UserService {
    return new UserService("https://example.test");
  }

  private validateId(id: string): boolean {
    return id.trim().length > 0;
  }

  protected formatEndpoint(path: string): string {
    return `${this.baseUrl}/${path}`;
  }

  #internalReset(): void {
    this.cache.clear();
  }
}
"""


@pytest.fixture
def ts_mixed_targets_fixture() -> str:
    """TypeScript snippet mixing top-level functions, comments, and a class."""
    return """
// class FakeCommentClass { public ignored(): void {} }
const banner = "class FakeStringClass { public alsoIgnored(): void {} }";

export function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

export abstract class BaseClient {
  abstract connect(): Promise<void>;

  public async ping(retries: number = 1): Promise<boolean> {
    return retries >= 0;
  }
}
"""


def test_generate_tests_discovers_ts_public_and_async_class_methods(
    ts_service_class_fixture: str,
):
    response = client.post(
        "/api/ai/generate-tests",
        json={
            "code": ts_service_class_fixture,
            "language": "typescript",
            "framework": "jest",
        },
    )
    assert response.status_code == 200
    data = response.json()
    joined = "\n".join(data["tests"])

    assert data["count"] == 3
    assert "describe('UserService.getUser'" in joined
    assert "describe('UserService.fetchProfile'" in joined
    assert "describe('UserService.createDefault'" in joined

    # Async method should emit async test callbacks and await hint
    fetch_stub = next(t for t in data["tests"] if "UserService.fetchProfile" in t)
    assert "async () => {" in fetch_stub
    assert "await instance.fetchProfile(...)" in fetch_stub

    # Non-public / constructor members must not be proposed as public test targets
    assert "constructor" not in joined
    assert "validateId" not in joined
    assert "formatEndpoint" not in joined
    assert "internalReset" not in joined


def test_generate_tests_discovers_ts_mixed_functions_and_class_methods(
    ts_mixed_targets_fixture: str,
):
    response = client.post(
        "/api/ai/generate-tests",
        json={
            "code": ts_mixed_targets_fixture,
            "language": "typescript",
            "framework": "vitest",
        },
    )
    assert response.status_code == 200
    data = response.json()
    joined = "\n".join(data["tests"])

    assert "describe('normalizeEmail'" in joined
    assert "describe('BaseClient.ping'" in joined
    assert "BaseClient.connect" not in joined
    assert "FakeCommentClass" not in joined
    assert "FakeStringClass" not in joined
