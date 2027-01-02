"""Automated tests for tracked background analysis jobs."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
from backend.jobs import (
    InMemoryJobStore,
    JobCapacityError,
    JobExpiredError,
    JobManager,
    JobRecord,
    JobStatus,
    SQLiteJobStore,
)


def _wait_for_terminal(client: TestClient, job_id: str, timeout: float = 3.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        res = client.get(f"/api/jobs/{job_id}")
        assert res.status_code == 200
        payload = res.json()
        if payload["status"] in {"completed", "failed"}:
            return payload
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not reach terminal state within {timeout}s")


@pytest.fixture()
def isolated_job_client(tmp_path, monkeypatch):
    store = SQLiteJobStore(db_path=tmp_path / "jobs.db", max_jobs=20, ttl_seconds=60)
    manager = JobManager(store=store, max_workers=2, timeout_seconds=5, execution_mode="background")
    monkeypatch.setattr(app_module, "job_store", store)
    monkeypatch.setattr(app_module, "job_manager", manager)
    try:
        yield TestClient(app_module.app), store, manager
    finally:
        manager.shutdown(wait=True)


def test_submit_and_complete_explain_job(isolated_job_client):
    client, _, _ = isolated_job_client
    submit = client.post(
        "/api/jobs/analyze",
        json={
            "operation": "explain",
            "code": "def add(a: int, b: int) -> int:\n    return a + b\n",
            "language": "python",
            "query": "explain",
        },
    )
    assert submit.status_code == 202
    submitted = submit.json()
    assert submitted["operation"] == "explain"
    assert submitted["poll_url"] == f"/api/jobs/{submitted['job_id']}"
    assert "expires_at" in submitted

    final = _wait_for_terminal(client, submitted["job_id"])
    assert final["status"] == "completed"
    assert final["progress"] == 100
    assert final["stage"] == "completed"
    assert "add" in final["result"]["analysis"]
    assert final["result"]["metadata"]["provider"] == "local-analyzer"


def test_submit_and_complete_test_generation_and_debug_jobs(isolated_job_client):
    client, _, _ = isolated_job_client

    test_job = client.post(
        "/api/jobs/analyze",
        json={
            "operation": "generate-tests",
            "code": "def square(n):\n    return n * n\n",
            "language": "python",
            "framework": "pytest",
        },
    )
    assert test_job.status_code == 202
    test_final = _wait_for_terminal(client, test_job.json()["job_id"])
    assert test_final["status"] == "completed"
    assert test_final["result"]["count"] == 1
    assert "test_square_happy_path" in test_final["result"]["tests"][0]

    debug_job = client.post(
        "/api/jobs/analyze",
        json={
            "operation": "debug",
            "code": "if (x == 1) { eval('1'); }",
            "language": "javascript",
        },
    )
    assert debug_job.status_code == 202
    debug_final = _wait_for_terminal(client, debug_job.json()["job_id"])
    assert debug_final["status"] == "completed"
    assert debug_final["result"]["count"] >= 2


def test_job_submission_rejects_empty_code(isolated_job_client):
    client, _, _ = isolated_job_client
    res = client.post(
        "/api/jobs/analyze",
        json={"operation": "explain", "code": "   ", "language": "python"},
    )
    assert res.status_code == 422


def test_missing_job_returns_404(isolated_job_client):
    client, _, _ = isolated_job_client
    res = client.get("/api/jobs/nonexistent-id")
    assert res.status_code == 404


def test_expired_job_returns_410_and_is_pruned(isolated_job_client):
    client, store, _ = isolated_job_client
    now = datetime.now(timezone.utc)
    expired = JobRecord(
        job_id="expired-123",
        operation="explain",
        status=JobStatus.COMPLETED,
        progress=100,
        stage="completed",
        message="Done",
        created_at=now - timedelta(hours=2),
        updated_at=now - timedelta(hours=2),
        expires_at=now - timedelta(seconds=1),
    )
    store.create(expired)

    res = client.get("/api/jobs/expired-123")
    assert res.status_code == 410
    assert client.get("/api/jobs/expired-123").status_code == 404


def test_list_and_delete_jobs(isolated_job_client):
    client, _, _ = isolated_job_client
    res = client.post(
        "/api/jobs/analyze",
        json={"operation": "debug", "code": "x = 1\n", "language": "python"},
    )
    job_id = res.json()["job_id"]
    _wait_for_terminal(client, job_id)

    listed = client.get("/api/jobs?status=completed&limit=10")
    assert listed.status_code == 200
    data = listed.json()
    assert data["count"] >= 1
    assert any(j["job_id"] == job_id for j in data["jobs"])
    assert data["bounds"]["max_jobs"] == 20

    deleted = client.delete(f"/api/jobs/{job_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get(f"/api/jobs/{job_id}").status_code == 404


def test_capacity_bounds_return_429_when_active_queue_is_full(tmp_path, monkeypatch):
    store = InMemoryJobStore(max_jobs=1, ttl_seconds=60)
    manager = JobManager(store=store, max_workers=1, timeout_seconds=5, execution_mode="background")
    monkeypatch.setattr(app_module, "job_store", store)
    monkeypatch.setattr(app_module, "job_manager", manager)
    client = TestClient(app_module.app)

    now = datetime.now(timezone.utc)
    store.create(
        JobRecord(
            job_id="active-1",
            operation="explain",
            status=JobStatus.RUNNING,
            progress=50,
            stage="analyzing",
            message="Busy",
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(seconds=60),
        )
    )

    try:
        res = client.post(
            "/api/jobs/analyze",
            json={"operation": "explain", "code": "x = 1\n", "language": "python"},
        )
        assert res.status_code == 429
    finally:
        manager.shutdown(wait=False)


def test_job_failure_and_timeout_states():
    store = InMemoryJobStore(max_jobs=10, ttl_seconds=60)
    manager = JobManager(store=store, max_workers=2, timeout_seconds=0.1, execution_mode="background")
    try:
        def failing_runner(_report):
            raise RuntimeError("boom")

        failed_job = manager.submit("explain", failing_runner)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            cur = manager.get_job(failed_job.job_id)
            if cur.is_terminal():
                break
            time.sleep(0.01)
        assert cur.status == JobStatus.FAILED
        assert cur.error is not None
        assert cur.error.code == "ANALYSIS_ERROR"
        assert "boom" in cur.error.message

        def slow_runner(_report):
            time.sleep(0.5)
            return {"ok": True}

        timed_out_job = manager.submit("explain", slow_runner)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            cur2 = manager.get_job(timed_out_job.job_id)
            if cur2.is_terminal():
                break
            time.sleep(0.01)
        assert cur2.status == JobStatus.FAILED
        assert cur2.error is not None
        assert cur2.error.code == "JOB_TIMEOUT"
    finally:
        manager.shutdown(wait=True)


def test_inline_execution_mode_for_serverless(tmp_path):
    store = SQLiteJobStore(db_path=tmp_path / "inline.db", max_jobs=5, ttl_seconds=60)
    manager = JobManager(store=store, max_workers=1, timeout_seconds=5, execution_mode="inline")
    try:
        rec = manager.submit(
            "explain",
            lambda report: (report(50, "analyzing", "Halfway"), {"analysis": "ok"})[1],
        )
        assert rec.status == JobStatus.COMPLETED
        assert rec.progress == 100
        assert rec.result == {"analysis": "ok"}
    finally:
        manager.shutdown(wait=False)


def test_in_memory_store_expiration_and_eviction():
    store = InMemoryJobStore(max_jobs=1, ttl_seconds=60)
    now = datetime.now(timezone.utc)
    done = JobRecord(
        job_id="done-1",
        operation="explain",
        status=JobStatus.COMPLETED,
        progress=100,
        stage="completed",
        message="Done",
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(seconds=60),
    )
    store.create(done)
    # Terminal job is evicted when capacity is reached
    active = done.model_copy(update={"job_id": "active-2", "status": JobStatus.QUEUED, "progress": 0})
    store.create(active)
    with pytest.raises(JobCapacityError):
        store.create(done.model_copy(update={"job_id": "blocked-3"}))

    expired = done.model_copy(
        update={"job_id": "exp-1", "expires_at": now - timedelta(seconds=5)}
    )
    store._jobs["exp-1"] = expired
    with pytest.raises(JobExpiredError):
        store.get("exp-1")
