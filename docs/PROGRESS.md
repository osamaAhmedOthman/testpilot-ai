# Progress

Last updated: 29 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.
Stage 0 is done when a Python script taps something on the emulator and a fresh clone passes `uv sync`, pytest and ruff.

## Current stage
0: environment check. Setup and repo done; the two done checks are still open.

## Verified by output
- `emulator -accel-check`: WHPX (10.0.26300) installed and usable
- `emulator -list-avds`: `testpilot`, `Medium_Phone_API_37.0`
- `adb devices`: `emulator-5554   device`
- `testpilot` AVD: API 35, google_apis, x86_64, `PlayStore.enabled=false`
- uv 0.13.10, git 2.51.1.windows.1
- Python 3.13.7 at `D:\apps\python\python_setup\python.exe` used for `.venv`
- In the local project: `uv run pytest` 1 passed, `uv run ruff check .` all passed
- C: free 12.5 GB (at the start of this chat)

## Reported, not shown by output
- Repository created on GitHub, connected and pushed (name, visibility and URL not shown; private `testpilot-ai` was recommended)
- `UV_PYTHON_INSTALL_DIR` set to `D:\apps\caches\uv_python` (command ran, not read back)

## Not done
- Python tap script
- Fresh clone check
- Nothing for stage 1 (no FastAPI, parser or controller code)

## Machine and paths
- Windows 11 Pro 26H2, 16 GB RAM, i7-9850H, PowerShell 5.1
- Project: `D:\my_projects\testpilot-ai`
- Android Studio `D:\Android\Studio`, SDK `D:\Android\Sdk`, AVDs `D:\Android\.android\avd`
- uv cache: `D:\apps\caches\uv_cache`
- An older uv-managed Python 3.12.16 is on C: (kept; other projects may use it)

## Project layout
- `src\testpilot_ai\` with `android\` and `api\` packages (only `__init__.py`)
- `tests\test_smoke.py`, `tests\fixtures\` (empty), `scripts\` (empty)
- `docs\PROJECT_GUIDE.md`, `docs\PROGRESS.md`, `.github\copilot-instructions.md`
- Dev dependencies: pytest 9.2.0, ruff 0.17.8; `uv.lock` present

## Decisions
- Studio, SDK, AVD and uv folders on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- FastAPI thin skeleton from stage 1; job management later
- Local emulator controlled by adb; one LangGraph agent
- Schemas are not final
- Model provider not chosen (Gemini or Groq)

## Open problems
- Internet and power cut once during an earlier image download: state download sizes first
- `Medium_Phone_API_37.0` is unused; deleting it was suggested, not confirmed

## Next step
Write `scripts\tap_check.py`: call `adb` with a fixed argument list (no shell), tap one known place on `testpilot`, and check that the screen changed. Then clone the repo into a new folder and run `uv sync`, `uv run pytest`, `uv run ruff check .`.

## Working preferences
- One step at a time: why in one or two lines, exact commands, how to check, then wait for output
- Files: full content, exact path, new or replaces which file
- `/caveman` style used during setup
