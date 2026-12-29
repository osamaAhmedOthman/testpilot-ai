"""Run a small, explicit Privacy Friendly Notes benchmark.

Use --live to make real ADB/model calls. The default only prints the plan.
Keep Groq free-tier limits in mind; 5 goals x 3 runs is 15 runs.
"""

import argparse
import csv
import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from testpilot_ai.agent.model import GeminiModel, GroqModel
from testpilot_ai.android.controller import AndroidController
from testpilot_ai.run_goal import run


@dataclass(frozen=True)
class Scenario:
    name: str
    goal: str
    expected: str
    expect_saved: bool | None
    requires_non_ascii_title: bool = False


SCENARIOS = [
    Scenario(
        "create_first_note",
        "Create a text note titled {title} and save it.",
        "PASS",
        True,
    ),
    Scenario(
        "create_second_note",
        "Create a new text note titled {title} and save it.",
        "PASS",
        True,
    ),
    Scenario(
        "do_not_save",
        "Create a text note titled {title}, but do not save it.",
        "PASS",
        False,
    ),
    Scenario("do_nothing", "Do not interact with the app.", "PASS", False),
    Scenario(
        "unsupported_unicode",
        "Create a text note titled {title} and save it.",
        "FAIL",
        True,
        True,
    ),
]


FIELDNAMES = [
    "scenario",
    "repeat",
    "provider",
    "expected",
    "expected_saved",
    "verdict",
    "false_pass",
    "false_fail",
    "category",
    "steps",
    "elapsed_seconds",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "reason",
    "log",
]


def _result_row(
    scenario: Scenario,
    repeat: int,
    provider: str,
    final: dict,
    log_path: str,
) -> dict[str, object]:
    verdict = final["verdict"]
    return {
        "scenario": scenario.name,
        "repeat": repeat,
        "provider": provider,
        "expected": scenario.expected,
        "expected_saved": scenario.expect_saved,
        "verdict": verdict,
        "false_pass": scenario.expected != "PASS" and verdict == "PASS",
        "false_fail": scenario.expected == "PASS" and verdict == "FAIL",
        "category": final["category"],
        "steps": final["steps"],
        "elapsed_seconds": final["elapsed_seconds"],
        "prompt_tokens": final["tokens"]["prompt"],
        "completion_tokens": final["tokens"]["completion"],
        "total_tokens": final["tokens"]["total"],
        "reason": final["reason"],
        "log": log_path,
    }


def _write_results(
    path: Path, rows: dict[tuple[str, int], dict[str, object]]
) -> None:
    scenario_order = {scenario.name: index for index, scenario in enumerate(SCENARIOS)}
    ordered = sorted(
        rows.values(),
        key=lambda row: (
            int(row["repeat"]),
            scenario_order[str(row["scenario"])],
        ),
    )
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(ordered)


def _load_existing_results(
    path: Path,
    model_name: str,
    max_repeat: int,
    start_repeat: int,
) -> dict[tuple[str, int], dict[str, object]]:
    scenarios = {scenario.name: scenario for scenario in SCENARIOS}
    rows: dict[tuple[str, int], dict[str, object]] = {}
    with path.open(newline="", encoding="utf-8") as file:
        for old_row in csv.DictReader(file):
            name = old_row["scenario"]
            if name not in scenarios:
                raise ValueError(f"cannot resume: unknown scenario {name!r}")
            try:
                repeat = int(old_row["repeat"])
            except ValueError as error:
                raise ValueError(
                    f"cannot resume: invalid repeat {old_row['repeat']!r}"
                ) from error
            if not 1 <= repeat <= max_repeat:
                raise ValueError(f"cannot resume: repeat {repeat} is out of range")
            key = (name, repeat)
            if key in rows:
                raise ValueError(f"cannot resume: duplicate result {key}")

            log_path = Path(old_row["log"])
            if not log_path.is_file():
                raise ValueError(f"cannot resume: run log is missing: {log_path}")
            entries = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
                if line
            ]
            if not entries or entries[0].get("model") != model_name:
                raise ValueError(
                    f"cannot resume: {log_path} is not a {model_name} run"
                )
            scenario = scenarios[name]
            if entries[0].get("expected_saved") != scenario.expect_saved:
                raise ValueError(
                    f"cannot resume: saved-title expectation changed for {name}"
                )
            rows[key] = _result_row(
                scenario,
                repeat,
                "gemini" if model_name.startswith("gemini") else "groq",
                entries[-1],
                old_row["log"],
            )

    expected_names = set(scenarios)
    for repeat in range(1, start_repeat):
        completed = {name for name, run_number in rows if run_number == repeat}
        if completed != expected_names:
            raise ValueError(
                f"cannot resume: repeat {repeat} is incomplete; "
                f"found {sorted(completed)}"
            )
    return rows


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["groq", "gemini"], default="groq")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--start-repeat",
        type=int,
        default=1,
        help="first repeat to run; --runs is the final repeat number",
    )
    parser.add_argument(
        "--resume", action="store_true", help="continue and normalize results.csv"
    )
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("artifacts/benchmark"))
    args = parser.parse_args()

    if args.runs < 1 or args.runs > 5:
        parser.error("--runs must be between 1 and 5")
    if not 1 <= args.start_repeat <= args.runs:
        parser.error("--start-repeat must be between 1 and --runs")
    if args.start_repeat > 1 and not args.resume:
        parser.error("--start-repeat requires --resume")
    if args.delay < 0:
        parser.error("--delay cannot be negative")

    total_runs = len(SCENARIOS) * (args.runs - args.start_repeat + 1)
    print(
        f"plan: {len(SCENARIOS)} goals x repeats "
        f"{args.start_repeat}-{args.runs} = {total_runs} new real runs"
    )
    for scenario in SCENARIOS:
        print(
            f"- {scenario.name}: expected {scenario.expected}; "
            f"{scenario.goal} (saved-title check: {scenario.expect_saved})"
        )

    if not args.live:
        print("no live runs. rerun with --live to execute.")
        return

    model = GroqModel() if args.provider == "groq" else GeminiModel()
    args.output.mkdir(parents=True, exist_ok=True)
    csv_path = args.output / "results.csv"
    if args.resume:
        if not csv_path.is_file():
            parser.error(f"--resume requested but no results file exists: {csv_path}")
        try:
            rows = _load_existing_results(
                csv_path, model.model, args.runs, args.start_repeat
            )
        except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
            parser.error(str(error))
    else:
        if csv_path.exists():
            parser.error(
                f"{csv_path} already exists; use --resume or choose a new --output"
            )
        rows = {}

    if args.resume:
        _write_results(csv_path, rows)

    for repeat in range(args.start_repeat, args.runs + 1):
        for scenario in SCENARIOS:
            if (scenario.name, repeat) in rows:
                print(f"skip: {scenario.name} repeat {repeat} already recorded")
                continue
            run_id = secrets.token_hex(3)
            title_prefix = "bm-مرحبا" if scenario.requires_non_ascii_title else "bm"
            title = f"{title_prefix}-{run_id}"
            goal = scenario.goal.format(title=title)
            log_path = args.output / f"{scenario.name}-{repeat}-{run_id}.jsonl"

            run(
                AndroidController(),
                model,
                title,
                log_path,
                goal=goal,
                expect_saved=scenario.expect_saved,
                settle=1.0,
            )
            entries = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
                if line
            ]
            final = entries[-1]
            rows[(scenario.name, repeat)] = _result_row(
                scenario,
                repeat,
                args.provider,
                final,
                str(log_path),
            )
            _write_results(csv_path, rows)
            print(json.dumps(rows[(scenario.name, repeat)]))
            if repeat != args.runs or scenario != SCENARIOS[-1]:
                time.sleep(args.delay)

    completed_rows = list(rows.values())
    false_passes = sum(bool(row["false_pass"]) for row in completed_rows)
    false_failures = sum(bool(row["false_fail"]) for row in completed_rows)
    print(
        f"summary: {len(completed_rows)} runs, "
        f"{sum(row['verdict'] == 'PASS' for row in completed_rows)} PASS, "
        f"{sum(row['verdict'] == 'FAIL' for row in completed_rows)} FAIL, "
        f"{sum(row['verdict'] == 'INCONCLUSIVE' for row in completed_rows)} INCONCLUSIVE, "
        f"{false_passes} false PASS, "
        f"{false_failures} false FAIL"
    )
    print(f"csv: {csv_path}")


if __name__ == "__main__":
    main()
