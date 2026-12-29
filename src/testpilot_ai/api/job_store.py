"""SQLite persistence for submitted Android test jobs."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel

from testpilot_ai.agent.verify import FailureCategory, Verdict

JobStatus = Literal[
    "queued", "running", "passed", "failed", "inconclusive", "cancelled"
]
Provider = Literal["groq", "gemini"]
_LEGACY_PACKAGE = "org.secuso.privacyfriendlynotes"


class JobRecord(BaseModel):
    id: UUID
    apk_path: str
    package_name: str
    goal: str
    expected_text: str
    expect_text_present: bool
    provider: Provider
    status: JobStatus
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    verdict: Verdict | None = None
    reason: str | None = None
    category: FailureCategory | None = None
    steps: int | None = None
    elapsed_seconds: float | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    log_path: str | None = None
    cancel_requested: bool = False


class JobStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    apk_path TEXT NOT NULL,
                    package_name TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    expected_text TEXT NOT NULL,
                    expect_text_present INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN (
                            'queued', 'running', 'passed', 'failed',
                            'inconclusive', 'cancelled'
                        )
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    verdict TEXT,
                    reason TEXT,
                    category TEXT,
                    steps INTEGER,
                    elapsed_seconds REAL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    log_path TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(jobs)").fetchall()
            }
            if "expected_text" not in columns:
                if "expected_title" not in columns:
                    raise RuntimeError("jobs table has no expected-text column")
                connection.execute(
                    "ALTER TABLE jobs RENAME COLUMN expected_title TO expected_text"
                )
                columns.add("expected_text")
            if "package_name" not in columns:
                connection.execute(
                    "ALTER TABLE jobs ADD COLUMN package_name TEXT NOT NULL "
                    f"DEFAULT '{_LEGACY_PACKAGE}'"
                )
            if "expect_text_present" not in columns:
                connection.execute(
                    "ALTER TABLE jobs ADD COLUMN expect_text_present "
                    "INTEGER NOT NULL DEFAULT 1"
                )
                if "expect_saved" in columns:
                    connection.execute(
                        """
                        UPDATE jobs SET expect_text_present = expect_saved
                        """
                    )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _record(row: sqlite3.Row) -> JobRecord:
        data = dict(row)
        data.pop("expect_saved", None)
        data["expect_text_present"] = bool(data["expect_text_present"])
        data["cancel_requested"] = bool(data["cancel_requested"])
        return JobRecord.model_validate(data)

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def create(
        self,
        *,
        apk_path: str,
        package_name: str,
        goal: str,
        expected_text: str,
        expect_text_present: bool,
        provider: Provider,
    ) -> JobRecord:
        now = self._now()
        record = JobRecord(
            id=uuid4(),
            apk_path=apk_path,
            package_name=package_name,
            goal=goal,
            expected_text=expected_text,
            expect_text_present=expect_text_present,
            provider=provider,
            status="queued",
            created_at=now,
            updated_at=now,
        )
        with self._connect() as connection:
            columns = [
                "id",
                "apk_path",
                "package_name",
                "goal",
                "expected_text",
                "expect_text_present",
                "provider",
                "status",
                "created_at",
                "updated_at",
            ]
            values: list[str | int] = [
                str(record.id),
                record.apk_path,
                record.package_name,
                record.goal,
                record.expected_text,
                int(record.expect_text_present),
                record.provider,
                record.status,
                now,
                now,
            ]
            legacy_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(jobs)").fetchall()
            }
            if "expect_saved" in legacy_columns:
                columns.append("expect_saved")
                values.append(int(record.expect_text_present))
            placeholders = ", ".join("?" for _ in columns)
            connection.execute(
                f"INSERT INTO jobs ({', '.join(columns)}) VALUES ({placeholders})",
                values,
            )
        return record

    def get(self, job_id: UUID) -> JobRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
        return None if row is None else self._record(row)

    def list_jobs(self, limit: int = 100) -> list[JobRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._record(row) for row in rows]

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM jobs GROUP BY status"
            ).fetchall()
        counts = {row["status"]: row["count"] for row in rows}
        return {
            "total": sum(counts.values()),
            "queued": counts.get("queued", 0),
            "running": counts.get("running", 0),
            "passed": counts.get("passed", 0),
            "failed": counts.get("failed", 0),
            "inconclusive": counts.get("inconclusive", 0),
            "cancelled": counts.get("cancelled", 0),
        }

    def queued_ids(self) -> list[UUID]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at"
            ).fetchall()
        return [UUID(row["id"]) for row in rows]

    def recover_interrupted(self) -> None:
        now = self._now()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE jobs
                SET status = 'inconclusive',
                    verdict = 'INCONCLUSIVE',
                    reason = 'worker restarted while the job was running',
                    category = 'environment',
                    completed_at = ?,
                    updated_at = ?,
                    cancel_requested = 0
                WHERE status = 'running'
                """,
                (now, now),
            )

    def mark_running(self, job_id: UUID) -> JobRecord | None:
        now = self._now()
        with self._connect() as connection:
            updated = connection.execute(
                """
                UPDATE jobs
                SET status = 'running', started_at = ?, updated_at = ?
                WHERE id = ? AND status = 'queued'
                """,
                (now, now, str(job_id)),
            )
            if updated.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
        if row is None or row["status"] != "running":
            return None
        return self._record(row)

    def request_cancel(self, job_id: UUID) -> JobRecord | None:
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
            if row is None:
                return None
            if row["status"] == "queued":
                connection.execute(
                    """
                    UPDATE jobs
                    SET status = 'cancelled', reason = 'cancelled before execution',
                        category = 'inconclusive', completed_at = ?,
                        updated_at = ?, cancel_requested = 1
                    WHERE id = ? AND status = 'queued'
                    """,
                    (now, now, str(job_id)),
                )
            elif row["status"] == "running":
                connection.execute(
                    """
                    UPDATE jobs SET cancel_requested = 1, updated_at = ?
                    WHERE id = ? AND status = 'running'
                    """,
                    (now, str(job_id)),
                )
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
        return self._record(row)

    def finish(
        self,
        job_id: UUID,
        *,
        status: JobStatus,
        verdict: Verdict | None,
        reason: str,
        category: FailureCategory,
        steps: int,
        elapsed_seconds: float,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        log_path: str | None,
    ) -> JobRecord | None:
        now = self._now()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE jobs
                SET status = ?, verdict = ?, reason = ?, category = ?,
                    steps = ?, elapsed_seconds = ?, prompt_tokens = ?,
                    completion_tokens = ?, total_tokens = ?, log_path = ?,
                    completed_at = ?, updated_at = ?
                WHERE id = ? AND status = 'running'
                """,
                (
                    status,
                    verdict,
                    reason,
                    category,
                    steps,
                    elapsed_seconds,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    log_path,
                    now,
                    now,
                    str(job_id),
                ),
            )
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (str(job_id),)
            ).fetchone()
        return None if row is None else self._record(row)
