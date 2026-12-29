from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from testpilot_ai.api.app import app

client = TestClient(app)


@pytest.fixture
def apk(tmp_path) -> str:
    path = tmp_path / "app.apk"
    path.write_bytes(b"x")
    return str(path)


def test_create_then_get(apk):
    created = client.post("/tests", json={"apk_path": apk, "goal": "add a note"})
    assert created.status_code == 201
    assert created.json()["status"] == "received"
    fetched = client.get(f"/tests/{created.json()['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == created.json()


@pytest.mark.parametrize(
    "change",
    [{"goal": "   "}, {"goal": "a" * 1001}, {"apk_path": "no.apk"}, {"extra": 1}],
)
def test_bad_request_is_rejected(apk, change):
    body = {"apk_path": apk, "goal": "add a note", **change}
    assert client.post("/tests", json=body).status_code == 422


def test_unknown_id_is_404():
    assert client.get(f"/tests/{uuid4()}").status_code == 404
