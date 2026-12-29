# TestPilot AI

Agent that tests Android apps from an APK and a plain-English goal.

Status: Stage 4 is verified with Privacy Friendly Notes and Privacy Friendly Shopping List. The Shopping List positive API run passed with `Pilot7731` visible on the emulator; its negative run correctly failed when the list was absent.

## Model provider

Copy `.env.example` to `.env` and set the API key for the provider you want to use.
Keep `.env` private; it is excluded from Git.

Run with Groq (default):

    uv run python -m testpilot_ai.run_goal

Run with Gemini:

    uv run python -m testpilot_ai.run_goal --provider gemini

## Local API and dashboard

Start one API process (the worker uses the single emulator sequentially):

    uv run uvicorn testpilot_ai.api.app:app --host 127.0.0.1 --port 8000 --workers 1

Open `http://127.0.0.1:8000/`. Submit the local APK path and a goal. The API reads the package name from the APK and uses Groq by default. For exact visible-text verification, include the desired text in a phrase such as `named Pilot7731`, `called "My List"`, or `titled "Trip plan"`. For delete/remove goals, explicitly state that the expected text should be absent; ambiguous destructive goals are rejected instead of assuming presence. Direct API callers can provide `package_name`, `expected_text`, `expect_text_present`, and `provider`.

The API persists jobs in `artifacts/testpilot.sqlite3`. `POST /tests` queues a job; `GET /tests`, `GET /tests/{id}`, and `GET /tests/summary` expose jobs and counts. Queued jobs resume after an API restart; a job interrupted while running is recorded as INCONCLUSIVE. Cancellation is immediate while queued and cooperative at the next safe checkpoint while running; an in-flight model or ADB call must return first. The worker has a 15-minute cooperative timeout.

The dashboard highlights the latest run and keeps older results under Earlier runs; history is preserved. Recognized first-run tutorials with visible Skip/Next controls are skipped before the model starts. A PASS requires the expected exact text or content description to be visible outside an `EditText` on the target app screen; this is explicit screen evidence, not proof of arbitrary task semantics. The controller can recover a fresh hierarchy when the UIAutomator CLI reports `could not get idle state`. The command-line runner still defaults to the Notes-specific check. Use a trusted APK and dedicated test emulator; the API has no authentication, so keep it bound to `127.0.0.1`.

Each agent run saves a final screenshot PNG beside its JSONL log under `artifacts/runs/`. Stage 5's fixed Notes/Shopping List baseline is available through `scripts/benchmark_generic.py`; it records one CSV row per run and supports `--resume`.

## Check

    uv sync
    uv run pytest -q
    uv run ruff check .
