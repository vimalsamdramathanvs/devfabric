"""Storage backends for tracked background analysis jobs.

Provides a storage-agnostic ``JobStore`` interface with two zero-dependency
implementations:
- ``SQLiteJobStore`` (default): persists jobs in a local SQLite database
  (WAL mode), surviving ``--reload`` restarts and multi-worker local setups as
  well as warm serverless containers (via ``/tmp``).
- ``InMemoryJobStore``: thread-safe in-memory store ideal for unit tests or
  ephemeral single-process runs.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from backend.jobs.models import JobRecord, JobStatus


class JobNotFoundError(KeyError):
    """Raised when a job ID does not exist in the store."""


class JobExpiredError(Exception):
    """Raised when a job has passed its expiration timestamp."""


class JobCapacityError(RuntimeError):
    """Raised when the job store is full of active (non-terminal) jobs."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobStore(ABC):
    """Abstract interface for bounded, expiring job persistence."""

    def __init__(self, max_jobs: int = 200, ttl_seconds: int = 3600) -> None:
        if max_jobs < 1:
            raise ValueError("max_jobs must be at least 1")
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be at least 1")
        self.max_jobs = max_jobs
        self.ttl_seconds = ttl_seconds

    @abstractmethod
    def create(self, record: JobRecord) -> JobRecord:
        """Persist a new job record, enforcing capacity and TTL bounds."""

    @abstractmethod
    def get(self, job_id: str) -> JobRecord:
        """Retrieve a job by ID, raising JobNotFoundError or JobExpiredError."""

    @abstractmethod
    def update(self, record: JobRecord) -> JobRecord:
        """Persist updates to an existing job record."""

    @abstractmethod
    def delete(self, job_id: str) -> bool:
        """Delete a job by ID. Returns True if it existed."""

    @abstractmethod
    def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 20,
    ) -> list[JobRecord]:
        """List non-expired jobs ordered by creation time descending."""

    @abstractmethod
    def prune_expired(self) -> int:
        """Remove all expired jobs and return the number removed."""

    @abstractmethod
    def stats(self) -> dict[str, Any]:
        """Return current store counts and configured bounds."""


class InMemoryJobStore(JobStore):
    """Thread-safe in-memory job store with TTL eviction and bounded capacity."""

    def __init__(self, max_jobs: int = 200, ttl_seconds: int = 3600) -> None:
        super().__init__(max_jobs=max_jobs, ttl_seconds=ttl_seconds)
        self._lock = threading.RLock()
        self._jobs: dict[str, JobRecord] = {}

    def _prune_locked(self, now: datetime) -> int:
        expired_ids = [
            jid for jid, rec in self._jobs.items() if rec.expires_at <= now
        ]
        for jid in expired_ids:
            del self._jobs[jid]
        return len(expired_ids)

    def _evict_if_full_locked(self) -> None:
        if len(self._jobs) < self.max_jobs:
            return
        terminal = sorted(
            (rec for rec in self._jobs.values() if rec.is_terminal()),
            key=lambda r: r.updated_at,
        )
        while len(self._jobs) >= self.max_jobs and terminal:
            oldest = terminal.pop(0)
            self._jobs.pop(oldest.job_id, None)
        if len(self._jobs) >= self.max_jobs:
            raise JobCapacityError(
                f"Job queue is at capacity ({self.max_jobs} active jobs). Try again later."
            )

    def create(self, record: JobRecord) -> JobRecord:
        with self._lock:
            self._prune_locked(_utc_now())
            self._evict_if_full_locked()
            self._jobs[record.job_id] = record.model_copy(deep=True)
            return record.model_copy(deep=True)

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                raise JobNotFoundError(job_id)
            if rec.expires_at <= _utc_now():
                del self._jobs[job_id]
                raise JobExpiredError(job_id)
            return rec.model_copy(deep=True)

    def update(self, record: JobRecord) -> JobRecord:
        with self._lock:
            if record.job_id not in self._jobs:
                raise JobNotFoundError(record.job_id)
            self._jobs[record.job_id] = record.model_copy(deep=True)
            return record.model_copy(deep=True)

    def delete(self, job_id: str) -> bool:
        with self._lock:
            return self._jobs.pop(job_id, None) is not None

    def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 20,
    ) -> list[JobRecord]:
        with self._lock:
            self._prune_locked(_utc_now())
            items = list(self._jobs.values())
            if status is not None:
                items = [r for r in items if r.status == status]
            items.sort(key=lambda r: r.created_at, reverse=True)
            return [r.model_copy(deep=True) for r in items[:limit]]

    def prune_expired(self) -> int:
        with self._lock:
            return self._prune_locked(_utc_now())

    def stats(self) -> dict[str, Any]:
        with self._lock:
            self._prune_locked(_utc_now())
            active = sum(1 for r in self._jobs.values() if not r.is_terminal())
            return {
                "backend": "memory",
                "stored_jobs": len(self._jobs),
                "active_jobs": active,
                "max_jobs": self.max_jobs,
                "ttl_seconds": self.ttl_seconds,
            }


class SQLiteJobStore(JobStore):
    """SQLite-backed job store compatible with local dev and single-host/warm serverless."""

    def __init__(
        self,
        db_path: Optional[str | Path] = None,
        max_jobs: int = 200,
        ttl_seconds: int = 3600,
    ) -> None:
        super().__init__(max_jobs=max_jobs, ttl_seconds=ttl_seconds)
        resolved = Path(db_path) if db_path else Path(tempfile.gettempdir()) / "devfabric_jobs.db"
        resolved.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = resolved
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_expires_at ON jobs (expires_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs (status, created_at DESC)"
            )

    def _prune_conn(self, conn: sqlite3.Connection, now_iso: str) -> int:
        cur = conn.execute("DELETE FROM jobs WHERE expires_at <= ?", (now_iso,))
        return cur.rowcount

    def _evict_if_full_conn(self, conn: sqlite3.Connection) -> None:
        total = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()["cnt"]
        if total < self.max_jobs:
            return
        excess = total - self.max_jobs + 1
        terminal_rows = conn.execute(
            """
            SELECT job_id FROM jobs
            WHERE status IN (?, ?)
            ORDER BY updated_at ASC
            LIMIT ?
            """,
            (JobStatus.COMPLETED.value, JobStatus.FAILED.value, excess),
        ).fetchall()
        if terminal_rows:
            ids = [(row["job_id"],) for row in terminal_rows]
            conn.executemany("DELETE FROM jobs WHERE job_id = ?", ids)

        remaining = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()["cnt"]
        if remaining >= self.max_jobs:
            raise JobCapacityError(
                f"Job queue is at capacity ({self.max_jobs} active jobs). Try again later."
            )

    def create(self, record: JobRecord) -> JobRecord:
        now_iso = _utc_now().isoformat()
        payload = record.model_dump_json()
        with self._lock, self._connect() as conn:
            self._prune_conn(conn, now_iso)
            self._evict_if_full_conn(conn)
            conn.execute(
                """
                INSERT INTO jobs (job_id, status, created_at, updated_at, expires_at, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.job_id,
                    record.status.value,
                    record.created_at.isoformat(),
                    record.updated_at.isoformat(),
                    record.expires_at.isoformat(),
                    payload,
                ),
            )
        return record.model_copy(deep=True)

    def get(self, job_id: str) -> JobRecord:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload, expires_at FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise JobNotFoundError(job_id)
            rec = JobRecord.model_validate_json(row["payload"])
            if rec.expires_at <= _utc_now():
                conn.execute("DELETE FROM jobs WHERE job_id = ?", (job_id,))
                conn.commit()
                raise JobExpiredError(job_id)
            return rec

    def update(self, record: JobRecord) -> JobRecord:
        payload = record.model_dump_json()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                SET status = ?, updated_at = ?, expires_at = ?, payload = ?
                WHERE job_id = ?
                """,
                (
                    record.status.value,
                    record.updated_at.isoformat(),
                    record.expires_at.isoformat(),
                    payload,
                    record.job_id,
                ),
            )
            if cur.rowcount == 0:
                raise JobNotFoundError(record.job_id)
        return record.model_copy(deep=True)

    def delete(self, job_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM jobs WHERE job_id = ?", (job_id,))
            return cur.rowcount > 0

    def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 20,
    ) -> list[JobRecord]:
        now_iso = _utc_now().isoformat()
        with self._lock, self._connect() as conn:
            self._prune_conn(conn, now_iso)
            if status is not None:
                rows = conn.execute(
                    """
                    SELECT payload FROM jobs
                    WHERE status = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (status.value, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT payload FROM jobs
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [JobRecord.model_validate_json(row["payload"]) for row in rows]

    def prune_expired(self) -> int:
        now_iso = _utc_now().isoformat()
        with self._lock, self._connect() as conn:
            return self._prune_conn(conn, now_iso)

    def stats(self) -> dict[str, Any]:
        now_iso = _utc_now().isoformat()
        with self._lock, self._connect() as conn:
            self._prune_conn(conn, now_iso)
            total = conn.execute("SELECT COUNT(*) AS cnt FROM jobs").fetchone()["cnt"]
            active = conn.execute(
                "SELECT COUNT(*) AS cnt FROM jobs WHERE status IN (?, ?)",
                (JobStatus.QUEUED.value, JobStatus.RUNNING.value),
            ).fetchone()["cnt"]
            return {
                "backend": "sqlite",
                "db_path": str(self.db_path),
                "stored_jobs": total,
                "active_jobs": active,
                "max_jobs": self.max_jobs,
                "ttl_seconds": self.ttl_seconds,
            }


def create_job_store() -> JobStore:
    """Create the configured JobStore from environment variables."""
    backend = os.getenv("DEVFABRIC_JOB_STORE", "sqlite").strip().lower()
    max_jobs = int(os.getenv("DEVFABRIC_MAX_JOBS", "200"))
    ttl_seconds = int(os.getenv("DEVFABRIC_JOB_TTL_SECONDS", "3600"))
    db_path = os.getenv("DEVFABRIC_JOB_STORE_PATH", "").strip() or None

    if backend == "memory":
        return InMemoryJobStore(max_jobs=max_jobs, ttl_seconds=ttl_seconds)
    return SQLiteJobStore(db_path=db_path, max_jobs=max_jobs, ttl_seconds=ttl_seconds)
