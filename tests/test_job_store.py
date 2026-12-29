import sqlite3
from uuid import uuid4

from testpilot_ai.api.job_store import JobStore


def create_job(store):
    return store.create(
        apk_path="notes.apk",
        package_name="com.example.notes",
        goal="Create note {evidence}",
        expected_text="tp-test",
        expect_text_present=True,
        provider="gemini",
    )


def test_create_read_update_and_count_jobs(tmp_path):
    path = tmp_path / "jobs.sqlite3"
    store = JobStore(path)
    created = create_job(store)

    assert store.get(created.id) == created
    running = store.mark_running(created.id)
    assert running is not None
    assert running.status == "running"
    assert running.started_at is not None

    finished = store.finish(
        created.id,
        status="passed",
        verdict="PASS",
        reason="verified",
        category="app",
        steps=3,
        elapsed_seconds=1.5,
        prompt_tokens=10,
        completion_tokens=2,
        total_tokens=12,
        log_path="artifacts/runs/test.jsonl",
    )
    assert finished is not None
    assert finished.status == "passed"
    assert finished.completed_at is not None
    assert finished.total_tokens == 12
    assert JobStore(path).get(created.id) == finished
    assert store.counts() == {
        "total": 1,
        "queued": 0,
        "running": 0,
        "passed": 1,
        "failed": 0,
        "inconclusive": 0,
        "cancelled": 0,
    }


def test_queued_jobs_can_be_cancelled_before_start(tmp_path):
    store = JobStore(tmp_path / "jobs.sqlite3")
    created = create_job(store)

    cancelled = store.request_cancel(created.id)

    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cancelled.reason == "cancelled before execution"
    assert store.mark_running(created.id) is None


def test_running_jobs_are_recovered_as_inconclusive_after_restart(tmp_path):
    store = JobStore(tmp_path / "jobs.sqlite3")
    created = create_job(store)
    assert store.mark_running(created.id) is not None

    restarted_store = JobStore(store.path)
    restarted_store.recover_interrupted()
    recovered = restarted_store.get(created.id)

    assert recovered is not None
    assert recovered.status == "inconclusive"
    assert recovered.verdict == "INCONCLUSIVE"
    assert recovered.category == "environment"


def test_legacy_notes_jobs_are_migrated_without_losing_history(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    job_id = uuid4()
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY, apk_path TEXT NOT NULL, goal TEXT NOT NULL,
                expected_title TEXT NOT NULL, expect_saved INTEGER NOT NULL,
                provider TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                started_at TEXT, completed_at TEXT, verdict TEXT, reason TEXT,
                category TEXT, steps INTEGER, elapsed_seconds REAL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0, log_path TEXT,
                cancel_requested INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        connection.execute(
            """
            INSERT INTO jobs (
                id, apk_path, goal, expected_title, expect_saved, provider,
                status, created_at, updated_at, verdict, reason, category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(job_id),
                "notes.apk",
                "Create note tp-legacy",
                "tp-legacy",
                1,
                "gemini",
                "passed",
                "2026-12-29T00:00:00+00:00",
                "2026-12-29T00:01:00+00:00",
                "PASS",
                "old run passed",
                "app",
            ),
        )

    store = JobStore(path)
    migrated = store.get(job_id)

    assert migrated is not None
    assert migrated.expected_text == "tp-legacy"
    assert migrated.expect_text_present is True
    assert migrated.package_name == "org.secuso.privacyfriendlynotes"
    assert migrated.reason == "old run passed"
    assert store.counts()["passed"] == 1

    created = create_job(store)

    assert store.get(created.id) == created
