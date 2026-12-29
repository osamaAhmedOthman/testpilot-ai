"""Run the fixed Stage 5 baseline on Notes and Shopping List.

Use --live for real ADB/model calls. Without it, print the plan only.
Each of the four scenarios runs three times; --resume continues from results.csv.
"""

import argparse
import csv
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from testpilot_ai.agent.model import GeminiModel, GroqModel
from testpilot_ai.android.apk import package_name_from_apk
from testpilot_ai.android.controller import AndroidController
from testpilot_ai.run_goal import run

RUNS = 3
PROVIDER_MODELS = {
    "groq": "openai/gpt-oss-20b",
    "gemini": "gemini-3.5-flash-lite",
}
FIELDNAMES = [
    "scenario",
    "app",
    "repeat",
    "provider",
    "model",
    "package",
    "apk_sha256",
    "expected_verdict",
    "expected_text_present",
    "expected_text",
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
    "screenshot",
]


@dataclass(frozen=True)
class Scenario:
    name: str
    app: str
    apk_argument: str
    package: str
    goal: str
    expected_verdict: str


SCENARIOS = (
    Scenario(
        "notes_create_save",
        "Notes",
        "notes_apk",
        "org.secuso.privacyfriendlynotes",
        "Create a text note titled {title}, save it, and close it.",
        "PASS",
    ),
    Scenario(
        "notes_noop_present_control",
        "Notes",
        "notes_apk",
        "org.secuso.privacyfriendlynotes",
        "Open the app and finish without creating or saving a note titled {title}.",
        "FAIL",
    ),
    Scenario(
        "shopping_create_save",
        "Shopping List",
        "shopping_apk",
        "privacyfriendlyshoppinglist.secuso.org.privacyfriendlyshoppinglist",
        "Create a new shopping list named {title}, save it, and return to the list overview.",
        "PASS",
    ),
    Scenario(
        "shopping_noop_present_control",
        "Shopping List",
        "shopping_apk",
        "privacyfriendlyshoppinglist.secuso.org.privacyfriendlyshoppinglist",
        "Open the app and finish without creating a shopping list named {title}.",
        "FAIL",
    ),
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _result_row(
    scenario: Scenario,
    repeat: int,
    provider: str,
    apk_sha256: str,
    expected_text: str,
    entries: list[dict],
    log_path: Path,
) -> dict[str, object]:
    final = entries[-1]
    verdict = final["verdict"]
    return {
        "scenario": scenario.name,
        "app": scenario.app,
        "repeat": repeat,
        "provider": provider,
        "model": entries[0]["model"],
        "package": scenario.package,
        "apk_sha256": apk_sha256,
        "expected_verdict": scenario.expected_verdict,
        "expected_text_present": True,
        "expected_text": expected_text,
        "verdict": verdict,
        "false_pass": scenario.expected_verdict == "FAIL" and verdict == "PASS",
        "false_fail": scenario.expected_verdict == "PASS" and verdict == "FAIL",
        "category": final["category"],
        "steps": final["steps"],
        "elapsed_seconds": final["elapsed_seconds"],
        "prompt_tokens": final["tokens"]["prompt"],
        "completion_tokens": final["tokens"]["completion"],
        "total_tokens": final["tokens"]["total"],
        "reason": final["reason"],
        "log": str(log_path.resolve()),
        "screenshot": final["screenshot_path"] or "",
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


def _load_results(
    path: Path,
    provider: str,
    model_name: str,
    apk_hashes: dict[str, str],
) -> dict[tuple[str, int], dict[str, object]]:
    scenarios = {scenario.name: scenario for scenario in SCENARIOS}
    rows: dict[tuple[str, int], dict[str, object]] = {}
    with path.open(newline="", encoding="utf-8") as file:
        for old_row in csv.DictReader(file):
            name = old_row["scenario"]
            if name not in scenarios:
                raise ValueError(f"cannot resume: unknown scenario {name!r}")
            scenario = scenarios[name]
            try:
                repeat = int(old_row["repeat"])
            except ValueError as error:
                raise ValueError(
                    f"cannot resume: invalid repeat {old_row['repeat']!r}"
                ) from error
            if not 1 <= repeat <= RUNS:
                raise ValueError(f"cannot resume: repeat {repeat} is out of range")
            key = (name, repeat)
            if key in rows:
                raise ValueError(f"cannot resume: duplicate result {key}")
            if old_row["provider"] != provider or old_row["model"] != model_name:
                raise ValueError("cannot resume: provider/model changed")
            if old_row["package"] != scenario.package:
                raise ValueError(f"cannot resume: package changed for {name}")
            apk_hash = apk_hashes[scenario.apk_argument]
            if old_row["apk_sha256"] != apk_hash:
                raise ValueError(f"cannot resume: APK changed for {name}")
            if (
                old_row["expected_verdict"] != scenario.expected_verdict
                or old_row["expected_text_present"] != "True"
            ):
                raise ValueError(f"cannot resume: scenario expectation changed for {name}")

            log_path = Path(old_row["log"])
            if not log_path.is_file():
                raise ValueError(f"cannot resume: run log is missing: {log_path}")
            try:
                entries = [
                    json.loads(line)
                    for line in log_path.read_text(encoding="utf-8").splitlines()
                    if line
                ]
            except (OSError, json.JSONDecodeError) as error:
                raise ValueError(f"cannot resume: invalid run log {log_path}") from error
            if (
                len(entries) < 2
                or entries[0].get("model") != model_name
                or entries[0].get("package") != scenario.package
                or entries[0].get("expected_text") != old_row["expected_text"]
                or entries[0].get("expect_text_present") is not True
                or entries[-1].get("verdict") != old_row["verdict"]
            ):
                raise ValueError(f"cannot resume: run log does not match {key}")
            screenshot = entries[-1].get("screenshot_path")
            if (
                not screenshot
                or not Path(screenshot).is_file()
                or old_row["screenshot"] != screenshot
            ):
                raise ValueError(f"cannot resume: final screenshot is missing for {key}")
            if old_row["reason"].startswith("HTTP 429:"):
                continue
            rows[key] = _result_row(
                scenario,
                repeat,
                provider,
                apk_hash,
                old_row["expected_text"],
                entries,
                log_path,
            )
    return rows


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--notes-apk", type=Path, required=True)
    parser.add_argument("--shopping-apk", type=Path, required=True)
    parser.add_argument("--provider", choices=("groq", "gemini"), default="groq")
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/stage5-baseline")
    )
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay cannot be negative")

    apk_paths = {
        "notes_apk": args.notes_apk.resolve(),
        "shopping_apk": args.shopping_apk.resolve(),
    }
    apk_hashes: dict[str, str] = {}
    for scenario in SCENARIOS:
        apk_path = apk_paths[scenario.apk_argument]
        if not apk_path.is_file():
            parser.error(f"APK not found: {apk_path}")
        if args.live:
            try:
                actual_package = package_name_from_apk(apk_path)
            except RuntimeError as error:
                parser.error(str(error))
            if actual_package != scenario.package:
                parser.error(
                    f"{apk_path} has package {actual_package!r}; "
                    f"{scenario.app} scenarios require {scenario.package!r}"
                )
        if scenario.apk_argument not in apk_hashes:
            apk_hashes[scenario.apk_argument] = _sha256(apk_path)

    total_runs = len(SCENARIOS) * RUNS
    print(f"plan: {len(SCENARIOS)} scenarios x {RUNS} repeats = {total_runs} runs")
    print(f"provider: {args.provider}; model: {PROVIDER_MODELS[args.provider]}")
    for scenario in SCENARIOS:
        print(
            f"- {scenario.app} / {scenario.name}: expected "
            f"{scenario.expected_verdict}; {scenario.goal}"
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
            rows = _load_results(
                csv_path, args.provider, model.model, apk_hashes
            )
        except (OSError, KeyError, ValueError, csv.Error) as error:
            parser.error(str(error))
    else:
        if csv_path.exists():
            parser.error(f"{csv_path} already exists; use --resume or choose new output")
        rows = {}

    if args.resume:
        _write_results(csv_path, rows)

    for repeat in range(1, RUNS + 1):
        for scenario in SCENARIOS:
            key = (scenario.name, repeat)
            if key in rows:
                print(f"skip: {scenario.name} repeat {repeat} already recorded")
                continue
            title = f"TP{repeat}{secrets.token_hex(3)}"
            expected_text = title
            goal = scenario.goal.format(title=title)
            log_path = args.output / f"{scenario.name}-{repeat}-{secrets.token_hex(3)}.jsonl"
            device = AndroidController()
            device.install(apk_paths[scenario.apk_argument])
            run(
                device,
                model,
                expected_text,
                log_path,
                goal=goal,
                expected_text=expected_text,
                expect_text_present=True,
                package=scenario.package,
            )
            entries = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
                if line
            ]
            if str(entries[-1].get("reason", "")).startswith("HTTP 429:"):
                raise SystemExit(
                    "provider request quota reached; run again with --resume "
                    "after the quota resets"
                )
            rows[key] = _result_row(
                scenario,
                repeat,
                args.provider,
                apk_hashes[scenario.apk_argument],
                expected_text,
                entries,
                log_path,
            )
            _write_results(csv_path, rows)
            print(json.dumps(rows[key]))
            if repeat != RUNS or scenario != SCENARIOS[-1]:
                time.sleep(args.delay)

    completed_rows = list(rows.values())
    false_passes = sum(bool(row["false_pass"]) for row in completed_rows)
    false_failures = sum(bool(row["false_fail"]) for row in completed_rows)
    print(
        f"summary: {len(completed_rows)} runs, "
        f"{sum(row['verdict'] == 'PASS' for row in completed_rows)} PASS, "
        f"{sum(row['verdict'] == 'FAIL' for row in completed_rows)} FAIL, "
        f"{sum(row['verdict'] == 'INCONCLUSIVE' for row in completed_rows)} INCONCLUSIVE, "
        f"{false_passes} false PASS, {false_failures} false FAIL"
    )
    print(f"csv: {csv_path.resolve()}")


if __name__ == "__main__":
    main()
