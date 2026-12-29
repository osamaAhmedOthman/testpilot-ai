"""A single serialized worker for emulator-backed test jobs."""

import json
import logging
import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv
from pydantic import BaseModel

from testpilot_ai.agent.model import GeminiModel, GroqModel, ModelError
from testpilot_ai.agent.verify import FailureCategory, Verdict
from testpilot_ai.android.controller import AndroidController
from testpilot_ai.android.screen import TargetError
from testpilot_ai.run_goal import run

from .job_store import JobRecord, JobStatus, JobStore

logger = logging.getLogger(__name__)


class JobOutcome(BaseModel):
    verdict: Verdict | None
    reason: str
    category: FailureCategory
    steps: int = 0
    elapsed_seconds: float = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    log_path: str | None = None
    cancelled: bool = False


JobRunner = Callable[[JobRecord, threading.Event], JobOutcome]


class JobNotCancellable(ValueError):
    pass


def _signal_timeout(
    cancel_event: threading.Event, timed_out: threading.Event
) -> None:
    timed_out.set()
    cancel_event.set()


def run_test_job(job: JobRecord, cancel_event: threading.Event) -> JobOutcome:
    if cancel_event.is_set():
        return JobOutcome(
            verdict=None,
            reason="cancelled before execution",
            category="inconclusive",
            cancelled=True,
        )
    load_dotenv()
    model = GeminiModel() if job.provider == "gemini" else GroqModel()
    device = AndroidController()
    log_path = Path("artifacts/runs") / f"job-{job.id}.jsonl"

    if cancel_event.is_set():
        return JobOutcome(
            verdict=None,
            reason="cancelled before installation",
            category="inconclusive",
            cancelled=True,
        )

    device.install(Path(job.apk_path))
    if cancel_event.is_set():
        return JobOutcome(
            verdict=None,
            reason="cancelled after APK installation",
            category="inconclusive",
            cancelled=True,
        )
    goal = (
        job.goal.replace("{evidence}", job.expected_text)
        .replace("{title}", job.expected_text)
    )
    run(
        device,
        model,
        job.expected_text,
        log_path,
        goal=goal,
        cancel_event=cancel_event,
        expected_text=job.expected_text,
        expect_text_present=job.expect_text_present,
        package=job.package_name,
    )

    entries = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    final = entries[-1]
    return JobOutcome(
        verdict=final["verdict"],
        reason=final["reason"],
        category=final["category"],
        steps=final["steps"],
        elapsed_seconds=final["elapsed_seconds"],
        prompt_tokens=final["tokens"]["prompt"],
        completion_tokens=final["tokens"]["completion"],
        total_tokens=final["tokens"]["total"],
        log_path=str(log_path),
        cancelled=final["reason"] == "run cancelled before verification",
    )


class JobWorker:
    def __init__(
        self,
        store: JobStore,
        runner: JobRunner = run_test_job,
        timeout_seconds: float = 900,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.store = store
        self.runner = runner
        self.timeout_seconds = timeout_seconds
        self._queue: queue.Queue[UUID] = queue.Queue()
        self._events: dict[UUID, threading.Event] = {}
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self.store.recover_interrupted()
        for job_id in self.store.queued_ids():
            self._queue.put(job_id)
        self._thread = threading.Thread(
            target=self._work,
            name="testpilot-job-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def enqueue(self, job_id: UUID) -> None:
        self._queue.put(job_id)

    def cancel(self, job_id: UUID) -> JobRecord | None:
        with self._lock:
            record = self.store.get(job_id)
            if record is None:
                return None
            if record.status not in ("queued", "running"):
                raise JobNotCancellable(
                    f"job is already {record.status} and cannot be cancelled"
                )
            record = self.store.request_cancel(job_id)
            if record is not None and record.status == "running":
                event = self._events.get(job_id)
                if event is not None:
                    event.set()
            return record

    def _work(self) -> None:
        while not self._stopping.is_set():
            try:
                job_id = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if self._stopping.is_set():
                break

            with self._lock:
                record = self.store.mark_running(job_id)
                if record is None:
                    continue
                cancel_event = threading.Event()
                if record.cancel_requested:
                    cancel_event.set()
                self._events[job_id] = cancel_event

            timed_out = threading.Event()
            timer = threading.Timer(
                self.timeout_seconds,
                _signal_timeout,
                args=(cancel_event, timed_out),
            )
            started = time.monotonic()
            timer.start()
            try:
                outcome = self.runner(record, cancel_event)
            except Exception as error:
                logger.exception("test job %s failed in the worker", job_id)
                category: FailureCategory = (
                    "agent"
                    if isinstance(error, (ModelError, TargetError))
                    else "environment"
                )
                outcome = JobOutcome(
                    verdict="INCONCLUSIVE",
                    reason=f"worker error: {type(error).__name__}: {error}",
                    category=category,
                    elapsed_seconds=round(time.monotonic() - started, 3),
                )
            finally:
                timer.cancel()

            elapsed = round(time.monotonic() - started, 3)
            if timed_out.is_set():
                outcome = outcome.model_copy(
                    update={
                        "verdict": "INCONCLUSIVE",
                        "reason": (
                            f"job timed out after {self.timeout_seconds:g}s; "
                            "stopped at the next safe checkpoint"
                        ),
                        "category": "environment",
                        "elapsed_seconds": elapsed,
                        "cancelled": False,
                    }
                )

            with self._lock:
                latest = self.store.get(job_id)
                cancelled = (
                    not timed_out.is_set()
                    and (
                        cancel_event.is_set()
                        or (latest is not None and latest.cancel_requested)
                        or outcome.cancelled
                    )
                )
                status: JobStatus
                if cancelled:
                    status = "cancelled"
                    outcome = outcome.model_copy(
                        update={
                            "verdict": None,
                            "reason": "cancelled by user",
                            "category": "inconclusive",
                            "elapsed_seconds": elapsed,
                            "cancelled": True,
                        }
                    )
                elif outcome.verdict == "PASS":
                    status = "passed"
                elif outcome.verdict == "FAIL":
                    status = "failed"
                else:
                    status = "inconclusive"
                self.store.finish(
                    job_id,
                    status=status,
                    verdict=outcome.verdict,
                    reason=outcome.reason,
                    category=outcome.category,
                    steps=outcome.steps,
                    elapsed_seconds=outcome.elapsed_seconds or elapsed,
                    prompt_tokens=outcome.prompt_tokens,
                    completion_tokens=outcome.completion_tokens,
                    total_tokens=outcome.total_tokens,
                    log_path=outcome.log_path,
                )
                self._events.pop(job_id, None)
