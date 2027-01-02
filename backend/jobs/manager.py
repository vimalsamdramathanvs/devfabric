"""Bounded background job execution and lifecycle manager."""

from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal, Optional

from backend.jobs.models import JobError, JobRecord, JobStatus
from backend.jobs.store import JobNotFoundError, JobStore

ProgressCallback = Callable[[int, str, str], None]
JobRunner = Callable[[ProgressCallback], dict[str, Any]]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobManager:
    """Coordinates job submission, bounded execution, progress, and timeouts."""

    def __init__(
        self,
        store: JobStore,
        max_workers: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        execution_mode: Optional[str] = None,
    ) -> None:
        self.store = store
        self.max_workers = max_workers if max_workers is not None else int(
            os.getenv("DEVFABRIC_JOB_WORKERS", "2")
        )
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else float(
            os.getenv("DEVFABRIC_JOB_TIMEOUT_SECONDS", "60")
        )
        raw_mode = (execution_mode or os.getenv("DEVFABRIC_JOB_EXECUTION_MODE", "auto")).strip().lower()
        if raw_mode == "auto":
            self.execution_mode = "inline" if os.getenv("VERCEL") else "background"
        elif raw_mode in {"background", "inline"}:
            self.execution_mode = raw_mode
        else:
            self.execution_mode = "background"

        self._executor = ThreadPoolExecutor(
            max_workers=max(1, self.max_workers),
            thread_name_prefix="devfabric-job",
        )
        self._lock = threading.RLock()
        self._cancelled: set[str] = set()
        self._timed_out: set[str] = set()

    def submit(
        self,
        operation: Literal["explain", "generate-tests", "debug"],
        runner: JobRunner,
    ) -> JobRecord:
        """Create a queued job and schedule it for execution."""
        now = _utc_now()
        record = JobRecord(
            job_id=uuid.uuid4().hex,
            operation=operation,
            status=JobStatus.QUEUED,
            progress=0,
            stage="queued",
            message="Queued for analysis",
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(seconds=self.store.ttl_seconds),
        )
        created = self.store.create(record)

        if self.execution_mode == "inline":
            self._execute_job(created.job_id, runner)
            try:
                return self.store.get(created.job_id)
            except JobNotFoundError:
                return created

        self._executor.submit(self._execute_job, created.job_id, runner)
        return created

    def _is_aborted(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._cancelled or job_id in self._timed_out

    def _mark_timeout(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._cancelled:
                return
            self._timed_out.add(job_id)

        try:
            current = self.store.get(job_id)
        except Exception:
            return

        if current.is_terminal():
            return

        now = _utc_now()
        current.status = JobStatus.FAILED
        current.progress = 100
        current.stage = "failed"
        current.message = f"Job timed out after {self.timeout_seconds:g}s"
        current.updated_at = now
        current.completed_at = now
        current.error = JobError(
            code="JOB_TIMEOUT",
            message=f"Analysis exceeded the {self.timeout_seconds:g}s execution limit.",
        )
        try:
            self.store.update(current)
        except JobNotFoundError:
            pass

    def _execute_job(self, job_id: str, runner: JobRunner) -> None:
        if self._is_aborted(job_id):
            return

        try:
            record = self.store.get(job_id)
        except Exception:
            return

        now = _utc_now()
        record.status = JobStatus.RUNNING
        record.progress = 10
        record.stage = "starting"
        record.message = "Starting analysis"
        record.started_at = now
        record.updated_at = now
        try:
            self.store.update(record)
        except JobNotFoundError:
            return

        timer: Optional[threading.Timer] = None
        if self.timeout_seconds > 0:
            timer = threading.Timer(self.timeout_seconds, self._mark_timeout, args=(job_id,))
            timer.daemon = True
            timer.start()

        def report_progress(progress: int, stage: str, message: str) -> None:
            if self._is_aborted(job_id):
                return
            try:
                latest = self.store.get(job_id)
            except Exception:
                return
            if latest.is_terminal():
                return
            latest.progress = max(0, min(99, progress))
            latest.stage = stage
            latest.message = message
            latest.updated_at = _utc_now()
            try:
                self.store.update(latest)
            except JobNotFoundError:
                pass

        try:
            result = runner(report_progress)
            if self._is_aborted(job_id):
                return
            latest = self.store.get(job_id)
            if latest.is_terminal():
                return
            done_at = _utc_now()
            latest.status = JobStatus.COMPLETED
            latest.progress = 100
            latest.stage = "completed"
            latest.message = "Analysis completed"
            latest.updated_at = done_at
            latest.completed_at = done_at
            latest.result = result
            latest.error = None
            self.store.update(latest)
        except Exception as exc:
            if self._is_aborted(job_id):
                return
            try:
                latest = self.store.get(job_id)
            except Exception:
                return
            if latest.is_terminal():
                return
            fail_at = _utc_now()
            latest.status = JobStatus.FAILED
            latest.progress = 100
            latest.stage = "failed"
            latest.message = f"Analysis failed: {exc}"
            latest.updated_at = fail_at
            latest.completed_at = fail_at
            latest.error = JobError(code="ANALYSIS_ERROR", message=str(exc))
            try:
                self.store.update(latest)
            except JobNotFoundError:
                pass
        finally:
            if timer is not None:
                timer.cancel()
            with self._lock:
                self._cancelled.discard(job_id)
                self._timed_out.discard(job_id)

    def get_job(self, job_id: str) -> JobRecord:
        return self.store.get(job_id)

    def list_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 20,
    ) -> tuple[list[JobRecord], dict[str, Any]]:
        jobs = self.store.list_jobs(status=status, limit=limit)
        stats = self.store.stats()
        stats["workers"] = self.max_workers
        stats["timeout_seconds"] = self.timeout_seconds
        stats["execution_mode"] = self.execution_mode
        return jobs, stats

    def delete_job(self, job_id: str) -> bool:
        with self._lock:
            self._cancelled.add(job_id)
        return self.store.delete(job_id)

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait)
