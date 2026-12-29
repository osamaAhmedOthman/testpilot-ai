# TestPilot AI

TestPilot AI runs an Android app from an APK, follows a plain-English goal, and reports whether expected on-screen evidence was observed. It uses a language model to select from a small allowlist of UI actions, Android Debug Bridge (ADB) to operate an emulator, and a separate verifier to determine the result.

## Project status

The implementation and delivery files are complete for this project scope. The local dashboard/API, generic APK workflow, persistent job queue, Android controller, verification, screenshots, CI workflow, Dockerfile, and Compose configuration are included. Local tests and lint pass. The Docker build and Compose configuration were not validated in this environment, so container deployment is not runtime-certified.

The planned 12-run Stage 5 reliability baseline was **intentionally deferred**. The first attempted run ended inconclusive because the Groq daily request limit was exhausted; it is not a completed evaluation. This project therefore does not claim a measured Stage 5 reliability rate or that exact visible text proves arbitrary task semantics.

## Features

- Submit an APK path and a natural-language goal through a local dashboard or API.
- Read the package name from the APK and run it on the `emulator-5554` ADB device.
- Use Groq (`openai/gpt-oss-20b`, default) or Gemini (`gemini-3.5-flash-lite`).
- Restrict model actions to validated taps, text entry, scrolling, back, and done.
- Keep job status and history in SQLite; serialize work because the emulator is shared.
- Record JSONL step logs and a final PNG screenshot for each agent run.
- Report PASS, FAIL, or INCONCLUSIVE with steps, elapsed time, token usage, and reason.

## How a test runs

1. The dashboard/API validates the APK path and goal, resolves the app package, and determines the exact text to check.
2. The worker installs the APK, clears that app's data, and launches it.
3. The agent observes UIAutomator hierarchy data, asks the configured model for one action, validates the action, and executes it through ADB.
4. The verifier relaunches the app and checks the requested evidence independently of the model.
5. The run log and final screenshot are saved under `artifacts/`.

The default evidence check requires exact text or a content description to be visible outside an editable text field. It is not a general semantic proof that every part of a user's goal was completed. The Notes command-line workflow has a Notes-specific saved-title check.

## Requirements

### Local development

- Python 3.13+
- [uv](https://docs.astral.sh/uv/)
- Android SDK Platform-Tools (`adb`) and Build-Tools (`aapt2`)
- A running Android emulator visible as `emulator-5554`
- A Groq or Gemini API key for live model runs

### Docker Compose

- Docker Desktop or Docker Engine with the Compose plugin
- A running Android emulator on the host, visible to the host ADB server as `emulator-5554`
- A provider API key

The container runs the API/worker and includes ADB plus `aapt2`; it does not run the emulator. It connects to the host ADB server over TCP.

## Configure a model key

Copy the example environment file and replace at least one placeholder with a real key:

```powershell
Copy-Item .env.example .env
```

Keep `.env` private; it is ignored by Git and excluded from Docker build context. Do not paste API keys into goals, logs, or source code.

## Run locally

Install the locked project and development dependencies:

```powershell
uv sync --locked --all-groups
```

Start the Android emulator and confirm ADB can see it:

```powershell
adb devices
```

Start the dashboard/API:

```powershell
uv run uvicorn testpilot_ai.api.app:app --host 127.0.0.1 --port 8000 --workers 1
```

Open <http://127.0.0.1:8000/>. Submit the local APK path and a goal, for example:

- APK: `C:\path\to\app.apk`
- Goal: `Create a shopping list named Pilot7731 and save it.`

Include the exact label to verify using wording such as `named Pilot7731`, `called "My List"`, or `titled "Trip plan"`. For a delete/remove goal, explicitly say the text should be absent; ambiguous destructive goals are rejected. The dashboard uses Groq by default.

The API has no authentication. Keep it bound to `127.0.0.1` and use trusted APKs on a dedicated test emulator.

## Run with Docker Compose

Compose exposes the dashboard only on the host loopback address. Android automation still requires the host emulator and an ADB server reachable from the container.

1. Configure `.env` as described above.
2. Put APKs in a local `apks/` folder in the repository. That folder is ignored by Git and mounted read-only into the container.
3. Start the emulator and make the host ADB server listen for the container:

   ```powershell
   adb kill-server
   adb -a start-server
   adb devices
   ```

   `adb -a` makes the ADB server listen on all network interfaces. ADB grants device-control access: use this only on a trusted development machine and restrict inbound TCP port `5037` with the host firewall to the Docker network. Do not expose it to the Internet or an untrusted LAN.

4. Build and start the service:

   ```powershell
   docker compose up --build
   ```

5. Open <http://127.0.0.1:8000/>. Since the browser submits a path that the container must read, enter the container path, for example `/apks/shopping.apk` (not the Windows host path).
6. Stop the service with `Ctrl+C`, then `docker compose down`. The named `testpilot-data` volume retains the SQLite database, run logs, and screenshots.

The Compose service connects to `host.docker.internal:5037`, runs one worker, and mounts `./apks` read-only at `/apks`. The container includes Android Platform-Tools and Build-Tools 35.0.0 for ADB and APK package-name inspection.

## API

- `GET /` — dashboard
- `POST /tests` — queue a test; returns HTTP 202
- `GET /tests?limit=100` — recent jobs
- `GET /tests/{id}` — job state and result
- `GET /tests/summary` — counts by status
- `POST /tests/{id}/cancel` — cancel a queued or running job

Example request for local execution:

```json
{
  "apk_path": "C:\\path\\to\\app.apk",
  "goal": "Create a shopping list named Pilot7731 and save it.",
  "provider": "groq"
}
```

For Docker, use the container path, such as `/apks/shopping.apk`. Optional API fields include `package_name`, `expected_text`, and `expect_text_present`; the dashboard infers the package and expected text from the APK and goal.

Jobs are persisted in SQLite. Queued jobs survive an API restart; a job interrupted while running is marked INCONCLUSIVE. Cancellation and the 15-minute worker timeout take effect at a safe checkpoint, after an in-flight model or ADB call returns.

## Tests and CI

Run the same checks used by GitHub Actions:

```powershell
uv run pytest -q
uv run ruff check .
```

`.github/workflows/ci.yml` is configured to run the locked test suite and Ruff on pushes to `main`, pull requests, and manual dispatch. CI uses fake models and mocked ADB; it does not require secrets, a live emulator, or the deferred reliability baseline. The workflow has not yet run on GitHub.

Optional hardware checks operate on the real emulator:

```powershell
uv run python -m testpilot_ai.android_check
uv run python -m testpilot_ai.apk_check C:\path\to\app.apk com.example.app
```

The APK check clears app data and deliberately forces a crash to test crash detection. Use only a dedicated test emulator.

## Results and limitations

- Run JSONL logs and screenshots: `artifacts/runs/`
- SQLite job database: `artifacts/testpilot.sqlite3`
- Benchmark outputs: `artifacts/benchmark/` and `artifacts/stage5-baseline/`
- Generated artifacts and local APKs are ignored by Git.
- Text entry supports printable ASCII only; Arabic and other non-ASCII input are not supported.
- Crash detection does not detect every freeze or ANR.
- First-run tutorials with recognized Skip/Next controls are skipped by setup code, not tested by the model.
- Screen content is sent to the selected model provider. Use test data, not sensitive personal data.
- Exact visible text is useful evidence, but it does not prove arbitrary task semantics.

## Project structure

```text
.
├── .github/
│   ├── copilot-instructions.md     Repository-specific coding guidance
│   └── workflows/
│       └── ci.yml                  GitHub Actions test and lint workflow
├── .dockerignore                   Files excluded from the container build context
├── .env.example                    Safe template for provider API keys
├── .gitignore                      Local secrets, APKs, virtualenvs, and artifacts
├── .python-version                 Python version used by uv
├── Dockerfile                      API image with Python, ADB, and Android Build-Tools
├── compose.yaml                    Local API container, APK mount, and persistent data
├── docs/
│   ├── PROGRESS.md                 Implemented stages, evidence, and known limits
│   └── PROJECT_GUIDE.md            Architecture, design decisions, and project guide
├── apks/                           Local APK inputs; ignored by Git
├── artifacts/                      Runtime database, logs, screenshots, benchmark data
├── scripts/
│   ├── benchmark_generic.py        Four-scenario Notes/Shopping List baseline runner
│   ├── benchmark_notes.py          Notes-only benchmark runner
│   └── capture_fixture.py          Save current emulator hierarchy as an XML fixture
├── src/testpilot_ai/
│   ├── agent/
│   │   ├── actions.py              Pydantic schema and validation for allowed actions
│   │   ├── loop.py                 Observe, decide, validate, act, and record
│   │   ├── model.py                Groq and Gemini structured-output clients
│   │   └── verify.py               Independent PASS/FAIL/INCONCLUSIVE checks
│   ├── android/
│   │   ├── apk.py                  Read and validate APK package metadata with aapt2
│   │   ├── controller.py           Fixed ADB lifecycle, observation, action, and screenshot calls
│   │   ├── screen.py               Parse UIAutomator XML and locate unique UI elements
│   │   └── uiautomator_dump.py     Fresh hierarchy fallback for idle-state failures
│   ├── api/
│   │   ├── app.py                  FastAPI routes, request validation, and app lifecycle
│   │   ├── dashboard.py            HTML dashboard and browser-side job interactions
│   │   ├── job_store.py            SQLite job records, status transitions, and counts
│   │   └── worker.py               Serialized emulator worker, recovery, cancel, and timeout
│   ├── __init__.py                 Package console entry point (currently a placeholder)
│   ├── android_check.py            Live ADB interaction check using Android Settings
│   ├── apk_check.py                Live install/reset/launch/crash-detection check
│   └── run_goal.py                 Direct Notes runner and shared agent-run implementation
├── tests/
│   ├── fixtures/                   Saved Android UI hierarchy XML samples
│   ├── test_agent.py               Agent loop and run logging tests
│   ├── test_api.py                 Request validation and API endpoint tests
│   ├── test_apk.py                 APK metadata parsing tests
│   ├── test_benchmark.py           Notes benchmark bookkeeping tests
│   ├── test_controller.py          ADB controller tests using a fake runner
│   ├── test_job_store.py           SQLite job lifecycle and persistence tests
│   ├── test_model.py               Provider request/response tests
│   ├── test_screen.py              UI hierarchy parsing and target matching tests
│   ├── test_uiautomator_dump.py    Instrumented hierarchy fallback tests
│   └── test_verify.py              Independent evidence and verdict tests
├── pyproject.toml                  Package metadata, dependencies, and tool config
└── uv.lock                         Locked dependency versions
```

`scripts/benchmark_generic.py` is available for a future evaluation, but the planned 12-run Stage 5 baseline was not completed and is not part of the project's completion claim.
