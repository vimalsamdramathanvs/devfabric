"""Tests for the dependency-free JavaScript/TypeScript parser and scanner.

Fixtures cover modules, classes, async functions, string/comment/regex
disambiguation, and malformed input, both at the parser level and through the
FastAPI endpoints that consume it.
"""

import pytest
from fastapi.testclient import TestClient

from app import app
from backend.js_parser import analyze_structure, mask_comments_and_strings, tokenize

client = TestClient(app)


@pytest.fixture
def js_module_fixture() -> str:
    """Module with static imports, exports, and a mix of function forms."""
    return """
import { readFile } from 'node:fs/promises';
import defaultExport, { named as alias } from './utils.js';

export const VERSION = '1.0.0';

export function normalizeEmail(raw) {
  return raw.trim().toLowerCase();
}

export async function loadConfig(path) {
  const text = await readFile(path, 'utf8');
  return JSON.parse(text);
}

const toId = (value) => String(value).toLowerCase();
"""


@pytest.fixture
def ts_class_fixture() -> str:
    """TypeScript class with modifiers, generics, fields, and fake code in literals."""
    return """
// class FakeCommentClass { public ignored(): void {} }
const banner = "class FakeStringClass { public alsoIgnored(): void {} }";

export abstract class BaseClient {
  private cache = new Map<string, string>();
  private handler = (value: string) => value.trim();

  constructor(private readonly baseUrl: string) {}

  abstract connect(): Promise<void>;

  public async ping<T>(retries: number = 1): Promise<T | null> {
    const pattern = /===\\s*/;
    if (pattern.test(this.baseUrl)) {
      return null;
    }
    return (await fetch(`${this.baseUrl}/ping`)) as T;
  }

  public static createDefault(): BaseClient {
    return new BaseClient("https://example.test");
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
def async_functions_fixture() -> str:
    """Async function declarations and async arrow functions."""
    return """
export async function load() {
  return await fetch('/x');
}

const toId = async (value) => String(value);

async function refresh() {
  await load();
}
"""


@pytest.fixture
def malformed_fixture() -> str:
    """Function with unclosed brackets to exercise parse-failure behavior."""
    return "function broken() {\n  return [1, 2;\n"


def test_tokenizer_ignores_strings_comments_and_regex():
    code = 'const s = "== eval(";\n// == console.log(\nconst r = /==/;\nconst ok = 1;\n'

    tokens = tokenize(code)
    assert not any(t.kind == "punctuator" and t.value == "==" for t in tokens)
    assert not any(t.kind == "identifier" and t.value in ("eval", "console") for t in tokens)

    masked = mask_comments_and_strings(code)
    assert len(masked) == len(code)
    assert masked.count("\n") == code.count("\n")
    for literal in ("eval", "console", "=="):
        assert literal not in masked


def test_analyze_structure_detects_modules(js_module_fixture: str):
    result = analyze_structure(js_module_fixture)

    assert len(result.imports) == 2
    assert result.imports[0] == "import { readFile } from 'node:fs/promises'"
    assert result.imports[1] == "import defaultExport, { named as alias } from './utils.js'"
    assert result.exports == ["VERSION", "normalizeEmail", "loadConfig"]

    by_name = {fn.name: fn for fn in result.functions}
    assert set(by_name) == {"normalizeEmail", "loadConfig", "toId"}
    assert by_name["normalizeEmail"].is_async is False
    assert by_name["loadConfig"].is_async is True
    assert by_name["toId"].kind == "arrow"
    assert result.has_async is True
    assert result.ok is True


def test_collect_imports_ignores_dynamic_import():
    code = (
        "import x from './x.js';\n"
        "import { y as z } from './y.js';\n"
        "const lazy = await import('./lazy.js');\n"
    )
    result = analyze_structure(code)
    assert result.imports == ["import x from './x.js'", "import { y as z } from './y.js'"]


def test_analyze_structure_detects_class_and_methods(ts_class_fixture: str):
    result = analyze_structure(ts_class_fixture)

    assert [info.name for info in result.classes] == ["BaseClient"]
    client_info = result.classes[0]
    assert client_info.is_exported is True
    assert client_info.is_abstract is True

    methods = set(client_info.methods)
    assert {"connect", "ping", "createDefault", "formatEndpoint", "internalReset"} <= methods
    # Constructors, fields, generic types, and member calls must not be methods.
    assert methods.isdisjoint({"constructor", "cache", "handler", "Map", "string", "test"})
    assert result.ok is True


def test_analyze_structure_detects_async_functions(async_functions_fixture: str):
    result = analyze_structure(async_functions_fixture)

    by_name = {fn.name: fn for fn in result.functions}
    assert by_name["load"].is_async is True
    assert by_name["toId"].is_async is True
    assert by_name["toId"].kind == "arrow"
    assert by_name["refresh"].is_async is True
    assert result.has_async is True


def test_analyze_structure_reports_unclosed_brackets(malformed_fixture: str):
    result = analyze_structure(malformed_fixture)

    assert result.ok is False
    assert result.errors
    assert all("Unclosed" in error.message for error in result.errors)
    # Recovered structure is still returned alongside the warnings.
    assert [fn.name for fn in result.functions] == ["broken"]


def test_analyze_structure_reports_unmatched_closing_brace():
    result = analyze_structure("const x = 1;\n}\n")
    assert result.ok is False
    assert any("Unmatched" in error.message for error in result.errors)


def test_explain_javascript_uses_parsed_structure(js_module_fixture: str):
    response = client.post(
        "/api/ai/explain",
        json={"code": js_module_fixture, "language": "javascript", "query": "explain"},
    )
    assert response.status_code == 200
    analysis = response.json()["analysis"]
    assert "normalizeEmail" in analysis
    assert "loadConfig" in analysis
    assert "Async Patterns" in analysis


def test_explain_typescript_ignores_fake_code_in_literals(ts_class_fixture: str):
    response = client.post(
        "/api/ai/explain",
        json={"code": ts_class_fixture, "language": "typescript", "query": "explain"},
    )
    assert response.status_code == 200
    analysis = response.json()["analysis"]
    assert "BaseClient" in analysis
    assert "FakeCommentClass" not in analysis
    assert "FakeStringClass" not in analysis


def test_explain_reports_parse_warnings_for_invalid_javascript(malformed_fixture: str):
    response = client.post(
        "/api/ai/explain",
        json={"code": malformed_fixture, "language": "javascript", "query": "explain"},
    )
    assert response.status_code == 200
    assert "Parse Warnings" in response.json()["analysis"]


def test_debug_javascript_ignores_literals_and_regex():
    code = (
        "const label = 'a == b';\n"
        "// real == comment\n"
        "const re = /==/;\n"
        "if (x == 1) { return label; }\n"
    )
    response = client.post(
        "/api/ai/debug",
        json={"code": code, "query": "debug", "language": "javascript"},
    )
    assert response.status_code == 200
    details = response.json()["details"]

    loose = [item for item in details if "Loose equality" in item["message"]]
    assert len(loose) == 1
    assert loose[0]["line"] == 4
    assert not any(item["severity"] == "error" for item in details)


def test_debug_javascript_reports_unbalanced_brackets(malformed_fixture: str):
    response = client.post(
        "/api/ai/debug",
        json={"code": malformed_fixture, "query": "debug", "language": "javascript"},
    )
    assert response.status_code == 200
    details = response.json()["details"]
    errors = [item for item in details if item["severity"] == "error"]
    assert errors
    assert any("Unclosed" in item["message"] for item in errors)
