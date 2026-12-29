"""Local API and dashboard for serialized Android test jobs."""

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from testpilot_ai.android.apk import ApkMetadataError, package_name_from_apk
from testpilot_ai.android.controller import validate_package_name

from .dashboard import DASHBOARD_HTML
from .job_store import JobRecord, JobStore, Provider
from .worker import JobNotCancellable, JobRunner, JobWorker, run_test_job

_NAMED_TEXT = re.compile(
    r'''\b(?:named|called|titled)\s+(?:"([^"]+)"|'([^']+)'|([A-Za-z0-9][A-Za-z0-9_-]*))''',
    re.IGNORECASE,
)
_ABSENT_CONDITION = re.compile(
    r"\b(?:absent|not\s+(?:present|visible)|no\s+longer\s+"
    r"(?:present|visible|there)|gone)\b",
    re.IGNORECASE,
)
_DESTRUCTIVE_GOAL = re.compile(
    r"\b(?:delete|remove|erase|discard)\b",
    re.IGNORECASE,
)


def infer_expected_text(goal: str) -> str | None:
    """Infer an exact visible label from a task that names or quotes it."""
    match = _NAMED_TEXT.search(goal)
    if match is None:
        return None
    return next(value for value in match.groups() if value is not None)


def infer_expect_text_present(goal: str) -> bool | None:
    """Infer absence only from explicit evidence language; reject ambiguous deletion."""
    if _ABSENT_CONDITION.search(goal):
        return False
    if _DESTRUCTIVE_GOAL.search(goal):
        return None
    return True


class TestRequest(BaseModel):
    __test__ = False
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    apk_path: str
    package_name: str | None = None
    goal: str = Field(min_length=1, max_length=1000)
    expected_text: str | None = Field(default=None, min_length=1, max_length=300)
    expect_text_present: bool | None = None
    provider: Provider = "groq"

    @field_validator("apk_path")
    @classmethod
    def apk_must_exist(cls, value: str) -> str:
        path = Path(value)
        if path.suffix.lower() != ".apk" or not path.is_file():
            raise ValueError("must be the path of an existing .apk file")
        return value

    @field_validator("package_name")
    @classmethod
    def package_name_is_valid(cls, value: str | None) -> str | None:
        return None if value is None else validate_package_name(value)


def create_app(
    database_path: Path | None = None,
    runner: JobRunner = run_test_job,
    timeout_seconds: float = 900,
) -> FastAPI:
    configured_path = Path(
        os.environ.get("TESTPILOT_DB_PATH", "").strip()
        or "artifacts/testpilot.sqlite3"
    )
    store = JobStore(database_path or configured_path)
    worker = JobWorker(store, runner=runner, timeout_seconds=timeout_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        worker.start()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(title="TestPilot AI", lifespan=lifespan)
    app.state.job_store = store
    app.state.job_worker = worker

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> HTMLResponse:
        return HTMLResponse(DASHBOARD_HTML)

    @app.post("/tests", status_code=202, response_model=JobRecord)
    def create_test(request: TestRequest) -> JobRecord:
        expected_text = request.expected_text or infer_expected_text(request.goal)
        if expected_text is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Include the exact text that should appear in the goal, "
                    "for example: create a list named Pilot7731"
                ),
            )
        expect_text_present = request.expect_text_present
        if expect_text_present is None:
            expect_text_present = infer_expect_text_present(request.goal)
        if expect_text_present is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "For delete/remove goals, state that the expected text "
                    "should be absent, or set expect_text_present explicitly."
                ),
            )
        if len(expected_text) > 300:
            raise HTTPException(
                status_code=422,
                detail="inferred visible text must be at most 300 characters",
            )
        try:
            package_name = request.package_name or package_name_from_apk(
                Path(request.apk_path)
            )
        except ApkMetadataError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        record = store.create(
            apk_path=request.apk_path,
            package_name=package_name,
            goal=request.goal,
            expected_text=expected_text,
            expect_text_present=expect_text_present,
            provider=request.provider,
        )
        worker.enqueue(record.id)
        return record

    @app.get("/tests", response_model=list[JobRecord])
    def list_tests(limit: int = Query(default=100, ge=1, le=500)) -> list[JobRecord]:
        return store.list_jobs(limit)

    @app.get("/tests/summary")
    def test_summary() -> dict[str, int]:
        return store.counts()

    @app.get("/tests/{job_id}", response_model=JobRecord)
    def get_test(job_id: UUID) -> JobRecord:
        record = store.get(job_id)
        if record is None:
            raise HTTPException(status_code=404, detail="test not found")
        return record

    @app.post(
        "/tests/{job_id}/cancel", status_code=202, response_model=JobRecord
    )
    def cancel_test(job_id: UUID) -> JobRecord:
        try:
            record = worker.cancel(job_id)
        except JobNotCancellable as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        if record is None:
            raise HTTPException(status_code=404, detail="test not found")
        return record

    return app


app = create_app()
