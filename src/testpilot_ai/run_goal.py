"""Run the Notes goal end to end.

Usage: uv run python -m testpilot_ai.run_goal [--provider groq|gemini]
This deletes the Notes app's data. Use it only on the test emulator.
"""

import argparse
import json
import secrets
import time
from pathlib import Path

from dotenv import load_dotenv

from testpilot_ai.agent.loop import run_loop
from testpilot_ai.agent.model import GeminiModel, GroqModel, Model, ModelError
from testpilot_ai.agent.verify import Verdict, check_note_saved
from testpilot_ai.android.controller import AdbError, AndroidController
from testpilot_ai.android.screen import TargetError, find

PACKAGE = "org.secuso.privacyfriendlynotes"


def run(
    device: AndroidController,
    model: Model,
    title: str,
    log_path: Path,
    settle: float = 1.0,
) -> tuple[Verdict, str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as file:

        def log(entry: dict) -> None:
            line = json.dumps(entry)
            print(line)
            file.write(line + "\n")
            file.flush()

        goal = f"Create a text note titled {title} and save it."
        log({"goal": goal, "model": getattr(model, "model", "fake")})
        try:
            device.reset(PACKAGE)
            device.clear_crashes()
            device.launch(PACKAGE)
            screen = device.wait_for(package=PACKAGE, timeout=20)
            # Test setup, not part of the goal: close the first-run tutorial.
            if find(screen, text="Skip", package=PACKAGE):
                device.tap(text="Skip", package=PACKAGE)
                time.sleep(settle)
                log({"setup": "skipped the tutorial"})
            stopped = run_loop(device, model, goal, PACKAGE, log, settle=settle)
            log({"stopped": stopped})
            verdict, reason = check_note_saved(device, PACKAGE, title)
        except (AdbError, ModelError, TargetError, TimeoutError) as error:
            verdict, reason = "INCONCLUSIVE", str(error)
        log({"verdict": verdict, "reason": reason})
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
