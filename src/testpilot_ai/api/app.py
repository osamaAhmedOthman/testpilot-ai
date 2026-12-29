"""Thin API skeleton: it accepts and returns test requests, but runs nothing yet.

Records live in memory and are lost on restart. Local use only.
"""

from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TestRequest(BaseModel):
    __test__ = False  # not a pytest class
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    apk_path: str
    goal: str = Field(min_length=1, max_length=1000)

    @field_validator("apk_path")
    @classmethod
    def apk_must_exist(cls, value: str) -> str:
        path = Path(value)
        if path.suffix.lower() != ".apk" or not path.is_file():
            raise ValueError("must be the path of an existing .apk file")
        return value


class TestRecord(BaseModel):
    __test__ = False

    id: UUID
    apk_path: str
    goal: str
    status: Literal["received"] = "received"


app = FastAPI(title="TestPilot AI")
_tests: dict[UUID, TestRecord] = {}


@app.post("/tests", status_code=201)
def create_test(request: TestRequest) -> TestRecord:
    record = TestRecord(id=uuid4(), **request.model_dump())
    _tests[record.id] = record
    return record


@app.get("/tests/{test_id}")
def get_test(test_id: UUID) -> TestRecord:
    record = _tests.get(test_id)
    if record is None:
        raise HTTPException(status_code=404, detail="test not found")
    return record
