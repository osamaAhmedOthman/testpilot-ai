"""Run the Notes goal end to end.

Usage: uv run python -m testpilot_ai.run_goal [--provider groq|gemini]
This deletes the Notes app's data. Use it only on the test emulator.
"""

import argparse
import json
import secrets
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

from testpilot_ai.agent.loop import run_loop
from testpilot_ai.agent.model import GeminiModel, GroqModel, Model, ModelError
from testpilot_ai.agent.verify import (
    FailureCategory,
    Verdict,
    check_note_saved,
    check_text_evidence,
)
from testpilot_ai.android.controller import AdbError, AndroidController
from testpilot_ai.android.screen import TargetError, UIElement

PACKAGE = "org.secuso.privacyfriendlynotes"


def tutorial_skip_target(
    screen: list[UIElement], package: str
) -> UIElement | None:
    app = [element for element in screen if element.package == package]
    labels = {
        element.text.strip().casefold()
        for element in app
        if element.text.strip()
    }
    skip_buttons = [
        element
        for element in app
        if element.text.strip().casefold() == "skip"
        and element.clickable
        and element.enabled
    ]
    if len(skip_buttons) != 1:
        return None
    if package == PACKAGE:
        return skip_buttons[0]
    has_next = any(
        element.text.strip().casefold() == "next"
        and element.clickable
        and element.enabled
        for element in app
    )
    looks_like_tutorial = "welcome" in labels or any(
        label.startswith("how to") for label in labels
    )
    return skip_buttons[0] if has_next and looks_like_tutorial else None


def category_for_error(error: Exception) -> FailureCategory:
    if isinstance(error, ModelError):
        return "agent"
    if isinstance(error, TargetError):
        return "agent"
    return "environment"


def run(
    device: AndroidController,
    model: Model,
    title: str,
    log_path: Path,
    settle: float = 1.0,
    goal: str | None = None,
    expect_saved: bool | None = True,
    cancel_event: threading.Event | None = None,
    expected_text: str | None = None,
    expect_text_present: bool = True,
    package: str = PACKAGE,
) -> tuple[Verdict, str]:
    started = time.perf_counter()
    reset_usage = getattr(model, "reset_usage", None)
    if callable(reset_usage):
        reset_usage()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as file:

        def log(entry: dict) -> None:
            line = json.dumps(entry)
            print(line)
            file.write(line + "\n")
            file.flush()

        goal = goal or f"Create a text note titled {title} and save it."
        start_entry: dict[str, object] = {
            "goal": goal,
            "model": getattr(model, "model", "fake"),
            "package": package,
        }
        if expected_text is None:
            start_entry["expected_saved"] = expect_saved
        else:
            start_entry["expected_text"] = expected_text
            start_entry["expect_text_present"] = expect_text_present
        log(start_entry)
        step_count = 0

        def observe(entry: dict) -> None:
            nonlocal step_count
            if "step" in entry:
                step_count = max(step_count, int(entry["step"]))
            log(entry)
        try:
            device.reset(package)
            device.clear_crashes()
            device.launch(package)
            screen = device.wait_for(package=package, timeout=20)
            # Test setup, not part of the goal: close the first-run tutorial.
            skip_target = tutorial_skip_target(screen, package)
            if skip_target is not None:
                device.tap_element(skip_target)
                time.sleep(settle)
                log({"setup": "skipped the tutorial"})
            stopped = run_loop(
                device,
                model,
                goal,
                package,
                observe,
                settle=settle,
                cancel_event=cancel_event,
            )
            log({"stopped": stopped})
            if stopped == "cancelled" or (
                cancel_event is not None and cancel_event.is_set()
            ):
                verdict, reason, category = (
                    "INCONCLUSIVE",
                    "run cancelled before verification",
                    "inconclusive",
                )
            else:
                if expected_text is None:
                    verdict, reason, category = check_note_saved(
                        device, package, title, expect_saved
                    )
                else:
                    verdict, reason, category = check_text_evidence(
                        device, package, expected_text, expect_text_present
                    )
                if stopped in ("loop", "step_limit") and verdict == "FAIL":
                    category = "agent"
        except (AdbError, ModelError, TargetError, TimeoutError) as error:
            verdict, reason = "INCONCLUSIVE", str(error)
            category = category_for_error(error)
        screenshot_path = None
        screenshot_error = None
        try:
            screenshot_path = str(
                device.capture_screenshot(log_path.with_suffix(".png"))
            )
        except (AdbError, OSError) as error:
            screenshot_error = str(error)
            if verdict == "INCONCLUSIVE":
                reason = f"{reason}; final screenshot unavailable: {error}"
            else:
                verdict, reason, category = (
                    "INCONCLUSIVE",
                    f"could not save final screenshot: {error}",
                    "environment",
                )
        elapsed_seconds = round(time.perf_counter() - started, 3)
        usage = getattr(model, "usage", {})
        final_entry = {
            "verdict": verdict,
            "reason": reason,
            "category": category,
            "steps": step_count,
            "elapsed_seconds": elapsed_seconds,
            "tokens": {
                "prompt": int(usage.get("prompt_tokens", 0) or 0),
                "completion": int(usage.get("completion_tokens", 0) or 0),
                "total": int(usage.get("total_tokens", 0) or 0),
            },
            "screenshot_path": screenshot_path,
        }
        if screenshot_error is not None:
            final_entry["screenshot_error"] = screenshot_error
        log(final_entry)
    return verdict, reason


def main() -> None:
    load_dotenv()  # API keys from .env; real environment variables win
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["groq", "gemini"], default="groq")
    args = parser.parse_args()
    model = GroqModel() if args.provider == "groq" else GeminiModel()
    title = f"tp-{secrets.token_hex(3)}"
    log_path = (
        Path("artifacts/runs") / f"{time.strftime('%Y%m%d-%H%M%S')}-{title}.jsonl"
    )
    verdict, _ = run(AndroidController(), model, title, log_path)
    print(f"log: {log_path}")
    raise SystemExit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
