"""Tests for the project analysis endpoint.

Covers per-file attribution, cross-file reference resolution, path validation,
and the bounded request limits described by the analyze-project feature.
"""

import pytest
from fastapi.testclient import TestClient

from app import MAX_PROJECT_FILES, app

client = TestClient(app)


@pytest.fixture
def js_project() -> list[dict[str, str]]:
    """Two related JavaScript files, one importing the other plus a missing one."""
    return [
        {
            "path": "src/main.js",
            "content": (
                "import { helper } from './util.js';\n"
                "import missing from './missing.js';\n"
                "\n"
                "export function main(x) {\n"
                "  if (x == 1) {\n"
                "    console.log('debug');\n"
                "  }\n"
                "  return helper(x);\n"
                "}\n"
            ),
        },
        {
            "path": "src/util.js",
            "content": "export function helper(value) {\n  return value;\n}\n",
        },
    ]


@pytest.fixture
def python_project() -> list[dict[str, str]]:
    """A small Python package using a relative import between modules."""
    return [
        {
            "path": "pkg/core.py",
            "content": (
                "from .helper import compute\n"
                "\n"
                "def run(value):\n"
                "    return compute(value)\n"
            ),
        },
        {
            "path": "pkg/helper.py",
            "content": "def compute(value):\n    return value\n",
        },
    ]


def _post(files: list[dict[str, str]], query: str = "analyze"):
    return client.post(
        "/api/ai/analyze-project",
        json={"files": files, "query": query},
    )


def test_analyze_project_attributes_findings_to_files(js_project: list[dict[str, str]]):
    response = _post(js_project)
    assert response.status_code == 200

    data = response.json()
    assert data["count"] == len(data["findings"])
    assert data["count"] >= 2

    # Every finding carries the file it belongs to.
    assert {finding["path"] for finding in data["findings"]} == {"src/main.js"}
    assert all(finding["path"] for finding in data["findings"])

    messages = " ".join(finding["message"] for finding in data["findings"])
    assert "Loose equality" in messages
    assert "console.log()" in messages

    summaries = {summary["path"]: summary for summary in data["files"]}
    assert summaries["src/main.js"]["finding_count"] >= 2
    assert summaries["src/util.js"]["finding_count"] == 0
    assert data["metadata"]["file_count"] == 2
    assert data["metadata"]["finding_count"] == data["count"]


def test_analyze_project_resolves_js_relative_references(js_project: list[dict[str, str]]):
    response = _post(js_project)
    data = response.json()

    summaries = {summary["path"]: summary for summary in data["files"]}
    main = summaries["src/main.js"]
    assert main["language"] == "javascript"
    assert main["references"] == ["src/util.js"]
    assert main["unresolved_references"] == ["./missing.js"]


def test_analyze_project_resolves_python_relative_imports(python_project: list[dict[str, str]]):
    response = _post(python_project)
    data = response.json()

    summaries = {summary["path"]: summary for summary in data["files"]}
    core = summaries["pkg/core.py"]
    assert core["language"] == "python"
    assert core["references"] == ["pkg/helper.py"]
    assert core["unresolved_references"] == []
    assert ".helper" in core["imports"]


def test_analyze_project_ignores_references_in_strings_and_comments():
    files = [
        {
            "path": "a.js",
            "content": (
                "// import ghost from './ghost.js';\n"
                "const label = \"import other from './other.js'\";\n"
                "export const value = 1;\n"
            ),
        },
    ]
    data = _post(files).json()
    summary = data["files"][0]
    assert summary["references"] == []
    assert summary["unresolved_references"] == []


def test_analyze_project_skips_unsupported_files():
    files = [
        {"path": "README.md", "content": "# Hello\n"},
        {"path": "app.py", "content": "value = 1\n"},
    ]
    data = _post(files).json()

    summaries = {summary["path"]: summary for summary in data["files"]}
    assert summaries["README.md"]["skipped"] is True
    assert summaries["README.md"]["language"] is None
    assert summaries["app.py"]["skipped"] is False
    assert data["metadata"]["skipped_file_count"] == 1
    assert data["metadata"]["analyzed_file_count"] == 1


def test_analyze_project_normalizes_paths():
    files = [{"path": "./src\\App.js", "content": "export const x = 1;\n"}]
    data = _post(files).json()
    assert data["files"][0]["path"] == "src/App.js"


def test_analyze_project_rejects_path_traversal():
    response = _post([{"path": "../secret.py", "content": "x = 1\n"}])
    assert response.status_code == 422


def test_analyze_project_rejects_absolute_paths():
    for bad_path in ("/etc/passwd", "C:\\Windows\\system.py"):
        response = _post([{"path": bad_path, "content": "x = 1\n"}])
        assert response.status_code == 422


def test_analyze_project_rejects_duplicate_paths():
    files = [
        {"path": "a.py", "content": "x = 1\n"},
        {"path": "./a.py", "content": "y = 2\n"},
    ]
    response = _post(files)
    assert response.status_code == 422


def test_analyze_project_rejects_empty_file_list():
    response = _post([])
    assert response.status_code == 422


def test_analyze_project_rejects_too_many_files():
    files = [{"path": f"file_{i}.py", "content": "x = 1\n"} for i in range(MAX_PROJECT_FILES + 1)]
    response = _post(files)
    assert response.status_code == 422


def test_analyze_project_rejects_empty_file_content():
    response = _post([{"path": "a.py", "content": "   "}])
    assert response.status_code == 422
