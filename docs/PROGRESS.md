# Progress

Last updated: 29 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.

## Current stage
Stage 0 (environment check): DONE.
Next: stage 1 (Android automation foundation), not started.

## Verified by output
- `emulator -accel-check`: WHPX (10.0.26300) installed and usable
- `emulator -list-avds`: `testpilot`, `Medium_Phone_API_37.0`
- `adb devices`: `emulator-5554   device`
- `testpilot` AVD: API 35, google_apis, x86_64, `PlayStore.enabled=false`
- uv 0.13.10, git 2.51.1.windows.1, Python 3.13.7
- `python -m testpilot_ai.tap_check`: PASS (tapped (407, 859), 'Airplane mode' appeared)
- Same with `--no-tap`: FAIL as intended
- Commit `b50888f` pushed to https://github.com/osamaAhmedOthman/testpilot-ai
- Fresh clone at `b50888f`: `uv sync --locked` ok, 2 tests passed, ruff clean

## Reported, not shown by output
- `UV_PYTHON_INSTALL_DIR` set to `D:\apps\caches\uv_python` (command ran, not read back)

## Not done
- Nothing for stage 1: no FastAPI, controller or real screen parser

## Machine and paths
- Windows 11 Pro 26H2, 16 GB RAM, i7-9850H, PowerShell 5.1
- Project: `D:\my_projects\testpilot-ai`
- Android Studio `D:\Android\Studio`, SDK `D:\Android\Sdk`, AVDs `D:\Android\.android\avd`
- uv cache: `D:\apps\caches\uv_cache`
- Python: `D:\apps\python\python_setup\python.exe`
- Start emulator: `D:\Android\Sdk\emulator\emulator.exe -avd testpilot`
- An older uv-managed Python 3.12.16 is on C: (kept; other projects may use it)

## Project layout
- `src\testpilot_ai\tap_check.py` (stage 0 script, also holds `parse_screen_xml`)
- `src\testpilot_ai\android\` and `api\` (only `__init__.py`)
- `tests\test_smoke.py`, `tests\fixtures\settings.xml` (307-byte small sample)
- `docs\PROJECT_GUIDE.md`, `docs\PROGRESS.md`, `.github\copilot-instructions.md`
- Dev dependencies: pytest 9.2.0, ruff 0.17.8; `uv.lock` present

## Decisions
- Studio, SDK, AVD and uv folders on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- FastAPI thin skeleton from stage 1; job management later
- Local emulator controlled by adb; one LangGraph agent
- Schemas are not final
- Model provider not chosen (Gemini or Groq)

## Known weaknesses to fix in stage 1
- `parse_screen_xml` returns `{text: bounds}`: duplicate texts overwrite each other and
  elements without text (icon buttons, input fields) are lost. Return a list of elements.
- It returns `{}` on bad XML, which hides the error.
- adb, parsing and the check are all in `tap_check.py`: split into `android\`.
- `adb shell` passes arguments through a shell on the device: typed text needs strict escaping.

## Open problems
- Internet and power cut once during an earlier image download: state download sizes first
- `Medium_Phone_API_37.0` is unused; deleting it was suggested, not confirmed

## Next step
Save a real UI dump from the emulator into `tests\fixtures\`, then write the screen parser
against it in `src\testpilot_ai\android\`, with tests.

## Working preferences
- One step at a time: why in one or two lines, exact commands, how to check, then wait for output
- Files: full content, exact path, new or replaces which file
- `/caveman` style used during setup
