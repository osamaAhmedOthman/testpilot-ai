import threading
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from testpilot_ai.api.app import create_app, infer_expected_text
from testpilot_ai.api.worker import JobOutcome


def successful_runner(job, _cancel_event):
    assert not _cancel_event.is_set()
    return JobOutcome(
        verdict="PASS",
        reason=f"verified {job.expected_text}",
        category="app",
        steps=2,
        elapsed_seconds=0.2,
        prompt_tokens=11,
        completion_tokens=3,
        total_tokens=14,
    )


@pytest.fixture
def apk(tmp_path) -> str:
    path = tmp_path / "app.apk"
    path.write_bytes(b"x")
    return str(path)


@pytest.fixture
def client(tmp_path):
    with TestClient(
        create_app(tmp_path / "jobs.sqlite3", runner=successful_runner)
    ) as test_client:
        yield test_client


def payload(apk_path: str) -> dict:
    return {
        "apk_path": apk_path,
        "package_name": "com.example.notes",
        "goal": "Create a note containing {evidence}.",
        "expected_text": "tp-test",
        "expect_text_present": True,
        "provider": "gemini",
    }


def wait_for_status(client, job_id: str, status: str) -> dict:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        response = client.get(f"/tests/{job_id}")
        assert response.status_code == 200
        record = response.json()
        if record["status"] == status:
            return record
        time.sleep(0.01)
    pytest.fail(f"job {job_id} did not reach status {status}")


def test_create_run_persist_and_get_job(client, apk):
    created = client.post("/tests", json=payload(apk))
    assert created.status_code == 202
    queued = created.json()
    assert queued["status"] == "queued"

    finished = wait_for_status(client, queued["id"], "passed")
    assert finished["goal"] == payload(apk)["goal"]
    assert finished["package_name"] == "com.example.notes"
    assert finished["expected_text"] == "tp-test"
    assert finished["verdict"] == "PASS"
    assert finished["category"] == "app"
    assert finished["steps"] == 2
    assert finished["total_tokens"] == 14
    assert client.get(f"/tests/{queued['id']}").json() == finished

    listed = client.get("/tests").json()
    assert [job["id"] for job in listed] == [queued["id"]]
    assert client.get("/tests/summary").json() == {
        "total": 1,
        "queued": 0,
        "running": 0,
        "passed": 1,
        "failed": 0,
        "inconclusive": 0,
        "cancelled": 0,
    }
    assert client.post(f"/tests/{queued['id']}/cancel").status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"goal": "   "},
        {"goal": "a" * 1001},
        {"apk_path": "no.apk"},
        {"package_name": "not a package"},
        {"expected_text": " "},
        {"provider": "unknown"},
        {"extra": 1},
    ],
)
def test_bad_request_is_rejected(client, apk, change):
    body = {**payload(apk), **change}
    assert client.post("/tests", json=body).status_code == 422


def test_dashboard_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "TestPilot AI" in response.text
    assert 'name="apk_path"' in response.text
    assert 'name="goal"' in response.text
    assert "expected text should be absent" in response.text
    assert 'name="package_name"' not in response.text
    assert 'name="expected_text"' not in response.text
    assert "Latest run" in response.text
    assert "Earlier runs" in response.text
    assert 'id="stats"' in response.text
    assert '["PASS", summary.passed]' in response.text
    assert '["FAIL", summary.failed]' in response.text
    assert '["INCONCLUSIVE", summary.inconclusive]' in response.text


@pytest.mark.parametrize(
    ("goal", "expected"),
    [
        ("Create a shopping list named Pilot7731.", "Pilot7731"),
        ('Create a list called "My Market List".', "My Market List"),
        ("Save a note titled 'Trip plan'.", "Trip plan"),
    ],
)
def test_infer_expected_text_from_goal(goal, expected):
    assert infer_expected_text(goal) == expected


def test_minimal_request_infers_package_and_evidence(client, apk, monkeypatch):
    monkeypatch.setattr(
        "testpilot_ai.api.app.package_name_from_apk",
        lambda _path: "com.example.shopping",
    )
    created = client.post(
        "/tests",
        json={
            "apk_path": apk,
            "goal": "Create a shopping list named Pilot7731.",
        },
    )

    assert created.status_code == 202
    finished = wait_for_status(client, created.json()["id"], "passed")
    assert finished["package_name"] == "com.example.shopping"
    assert finished["expected_text"] == "Pilot7731"
    assert finished["provider"] == "groq"


def test_minimal_request_requires_exact_verifiable_text(client, apk):
    response = client.post(
        "/tests",
        json={"apk_path": apk, "goal": "Open the app and inspect its settings."},
    )

    assert response.status_code == 422
    assert "exact text" in response.json()["detail"]


def test_destructive_goal_requires_explicit_absence_condition(
    client, apk, monkeypatch
):
    monkeypatch.setattr(
        "testpilot_ai.api.app.package_name_from_apk",
        lambda _path: "com.example.shopping",
    )
    response = client.post(
        "/tests",
        json={
            "apk_path": apk,
            "goal": "Delete the shopping list named Pilot7731.",
        },
    )

    assert response.status_code == 422
    assert "absent" in response.json()["detail"]


def test_minimal_delete_goal_infers_absence_from_explicit_condition(
    client, apk, monkeypatch
):
    monkeypatch.setattr(
        "testpilot_ai.api.app.package_name_from_apk",
        lambda _path: "com.example.shopping",
    )
    response = client.post(
        "/tests",
        json={
            "apk_path": apk,
            "goal": (
                "Delete the shopping list named Pilot7731 and confirm "
                "Pilot7731 is absent."
            ),
        },
    )

    assert response.status_code == 202
    finished = wait_for_status(client, response.json()["id"], "passed")
    assert finished["expected_text"] == "Pilot7731"
    assert finished["expect_text_present"] is False


def test_worker_resumes_persisted_queued_jobs(tmp_path):
    app = create_app(tmp_path / "restart.sqlite3", runner=successful_runner)
    queued = app.state.job_store.create(
        apk_path="notes.apk",
        package_name="com.example.notes",
        goal="Create note {evidence}",
        expected_text="tp-restart",
        expect_text_present=True,
        provider="gemini",
    )

    with TestClient(app) as test_client:
        finished = wait_for_status(test_client, str(queued.id), "passed")

    assert finished["verdict"] == "PASS"


def test_one_worker_serializes_jobs_and_cancels_queued_job(tmp_path, apk):
    first_started = threading.Event()
    release_first = threading.Event()
    second_started = threading.Event()

    def runner(job, cancel_event):
        if job.expected_text == "first":
            first_started.set()
            release_first.wait(2)
        else:
            second_started.set()
        return successful_runner(job, cancel_event)

    with TestClient(
        create_app(tmp_path / "serial.sqlite3", runner=runner)
    ) as test_client:
        first = test_client.post(
            "/tests", json={**payload(apk), "expected_text": "first"}
        ).json()
        assert first_started.wait(1)
        second = test_client.post(
            "/tests", json={**payload(apk), "expected_text": "second"}
        ).json()
        assert not second_started.is_set()

        cancelled = test_client.post(f"/tests/{second['id']}/cancel")
        assert cancelled.status_code == 202
        assert cancelled.json()["status"] == "cancelled"
        release_first.set()
        wait_for_status(test_client, first["id"], "passed")
        assert not second_started.is_set()


def test_running_job_can_be_cancelled_cooperatively(tmp_path, apk):
    started = threading.Event()

    def runner(job, cancel_event):
        started.set()
        cancel_event.wait(2)
        return JobOutcome(
            verdict="INCONCLUSIVE",
            reason=f"runner stopped for {job.expected_text}",
            category="inconclusive",
            cancelled=cancel_event.is_set(),
        )

    with TestClient(
        create_app(tmp_path / "cancel.sqlite3", runner=runner)
    ) as test_client:
        created = test_client.post("/tests", json=payload(apk)).json()
        assert started.wait(1)
        response = test_client.post(f"/tests/{created['id']}/cancel")
        assert response.status_code == 202
        assert response.json()["cancel_requested"] is True
        finished = wait_for_status(test_client, created["id"], "cancelled")
        assert finished["verdict"] is None
        assert finished["reason"] == "cancelled by user"


def test_worker_timeout_is_recorded_as_inconclusive(tmp_path, apk):
    def timeout_runner(_job, cancel_event):
        assert cancel_event.wait(2)
        return JobOutcome(
            verdict="INCONCLUSIVE",
            reason=f"runner stopped for {_job.id}",
            category="inconclusive",
        )

    with TestClient(
        create_app(
            tmp_path / "timeout.sqlite3",
            runner=timeout_runner,
            timeout_seconds=0.05,
        )
    ) as test_client:
        created = test_client.post("/tests", json=payload(apk)).json()
        finished = wait_for_status(test_client, created["id"], "inconclusive")
        assert "timed out" in finished["reason"]
        assert finished["category"] == "environment"


def test_unknown_id_is_404(client):
    assert client.get(f"/tests/{uuid4()}").status_code == 404
