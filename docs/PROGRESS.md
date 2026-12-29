# Progress

Last updated: 29 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.

## Current stage
Stage 1 (Android automation foundation): DONE.
Next: stage 2 (first complete local agent loop), in a new chat, not started.

## Verified by output
Stage 0:
- WHPX usable, AVD `testpilot` (API 35, google_apis, x86_64, no Play Store), `adb devices` shows `emulator-5554`
- Commit `b50888f` pushed to https://github.com/osamaAhmedOthman/testpilot-ai, fresh clone passed

Stage 1:
- `uv run pytest -q`: 37 passed (before the old smoke test was removed)
- `uv run ruff check .`: clean
- `python -m testpilot_ai.android_check`: PASS for launch/dump/wait, scroll, tap, type, no crash (Settings)
- `python -m testpilot_ai.apk_check` with Privacy Friendly Notes 2.2.2: PASS for install, reset, launch, no crash, forced crash detected
- API tried by hand with uvicorn: POST returned 201, GET returned 200
- Real fixtures: `settings_main.xml` (65 nodes, 49 without text), `settings_search.xml` (26 nodes, 1 EditText)

## Not verified
- Reported as okay, output not shown: removal of `tap_check.py` and `test_smoke.py`, the run after removal (expected 35 passed), commit and push
- Fresh clone of the stage 1 code (`uv sync --locked`, pytest, ruff)

## Known limits
- Typing is printable ASCII only (no Arabic)
- Crash detection does not catch freezes (ANR); only a forced Java crash was tested live, not a native one
- `reset` only checks that `pm clear` reports success
- `back()` is called in the live check but its effect is not checked
- API only records requests: in memory, lost on restart, no authentication, keep on 127.0.0.1
- A dialog from another package (for example a permission request) can cover the app under test

## Machine and paths
- Windows 11 Pro 26H2, 16 GB RAM, i7-9850H, PowerShell 5.1
- Project: `D:\my_projects\testpilot-ai`
- Android Studio `D:\Android\Studio`, SDK `D:\Android\Sdk`, AVDs `D:\Android\.android\avd`
- uv cache: `D:\apps\caches\uv_cache`
- Python 3.13.7: `D:\apps\python\python_setup\python.exe`
- Start emulator: `D:\Android\Sdk\emulator\emulator.exe -avd testpilot`
- Test APK: `C:\Users\win  11\Downloads\org.secuso.privacyfriendlynotes_105.apk` (package `org.secuso.privacyfriendlynotes`)

## Project layout
- `src\testpilot_ai\android\screen.py`: XML to list of `UIElement`; `find`, `find_one`
- `src\testpilot_ai\android\controller.py`: fixed adb actions (install, launch, stop, reset, dump, wait, tap, type, scroll, back, crash detection)
- `src\testpilot_ai\api\app.py`: `POST /tests`, `GET /tests/{id}`
- `src\testpilot_ai\android_check.py`, `apk_check.py`: live checks
- `scripts\capture_fixture.py`: save the current screen as a test fixture
- `tests\test_screen.py`, `test_controller.py`, `test_api.py`, `fixtures\`
- `docs\PROJECT_GUIDE.md`, `docs\PROGRESS.md`, `.github\copilot-instructions.md`
- Dependencies: fastapi 0.170.1, uvicorn 0.58.0; dev: pytest 9.2.0, ruff 0.17.8, httpx2 2.18.4

## Decisions
- Studio, SDK, AVD and uv folders on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- `find_one` refuses to guess: zero or several matches is an error
- `tap` dumps the screen again before tapping, to avoid stale positions
- Forcing a crash is a test-only command, not a controller action
- Local emulator controlled by adb; one LangGraph agent
- Schemas are not final
- Model provider not chosen (Gemini or Groq)

## Next step (stage 2)
1. Choose the model provider: check current free-tier limits and structured output support.
2. Define a small fixed action set the model can choose from, validated with Pydantic.
3. Pick one simple goal in the Notes app and a code check that decides PASS or FAIL without the model.

Stage 2 is done when that goal runs end to end locally.

## Working preferences
- Several related steps per message are fine, to move faster
- Whole files for download, with exact path, new or replaces, and what the file does in the project
- Exact commands, how to check, then wait for output
