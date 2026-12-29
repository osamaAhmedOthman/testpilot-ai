import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_notes.py"
_SPEC = importlib.util.spec_from_file_location("benchmark_notes", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)

_load_existing_results = _MODULE._load_existing_results
_write_results = _MODULE._write_results


def log_run(path, model="gemini-3.5-flash-lite", expected_saved=False):
    entries = [
        {"model": model, "expected_saved": expected_saved},
        {
            "verdict": "PASS",
            "reason": "notes list confirmed; title found 0 times",
            "category": "app",
            "steps": 5,
            "elapsed_seconds": 10.0,
            "tokens": {"prompt": 10, "completion": 2, "total": 12},
        },
    ]
    path.write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n",
        encoding="utf-8",
    )


def test_resume_recalculates_legacy_false_pass_label(tmp_path):
    results = tmp_path / "results.csv"
    with results.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["scenario", "repeat", "expected", "log"],
        )
        writer.writeheader()
        for scenario in _MODULE.SCENARIOS:
            run_log = tmp_path / f"{scenario.name}.jsonl"
            log_run(run_log, expected_saved=scenario.expect_saved)
            writer.writerow(
                {
                    "scenario": scenario.name,
                    "repeat": 1,
                    "expected": "FAIL" if scenario.name == "do_not_save" else scenario.expected,
                    "log": str(run_log),
                }
            )

    rows = _load_existing_results(
        results, "gemini-3.5-flash-lite", max_repeat=3, start_repeat=2
    )
    _write_results(results, rows)

    with results.open(newline="", encoding="utf-8") as file:
        row = next(csv.DictReader(file))
    assert row["expected"] == "PASS"
    assert row["false_pass"] == "False"
    assert row["false_fail"] == "False"


def test_resume_rejects_an_incomplete_prior_repeat(tmp_path):
    run_log = tmp_path / "do-nothing.jsonl"
    log_run(run_log, expected_saved=False)
    results = tmp_path / "results.csv"
    results.write_text(
        "scenario,repeat,log\n"
        f"do_nothing,1,{run_log}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="repeat 1 is incomplete"):
        _load_existing_results(
            results, "gemini-3.5-flash-lite", max_repeat=3, start_repeat=2
        )


def test_resume_rejects_logs_from_a_different_provider(tmp_path):
    run_log = tmp_path / "do-nothing.jsonl"
    log_run(run_log, model="openai/gpt-oss-20b", expected_saved=False)
    results = tmp_path / "results.csv"
    results.write_text(
        "scenario,repeat,log\n"
        f"do_nothing,1,{run_log}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="not a gemini-3.5-flash-lite run"):
        _load_existing_results(
            results, "gemini-3.5-flash-lite", max_repeat=3, start_repeat=1
        )
