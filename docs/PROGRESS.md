# Progress

Last updated: 29 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.

## Current stage
Stage 2 (first complete local agent loop): DONE.
Next: stage 3 (verification, recovery, evaluation), in a new chat, not started.

## Verified by output
Stage 0:
- WHPX usable, AVD `testpilot` (API 35, google_apis, x86_64, no Play Store), `adb devices` shows `emulator-5554`

Stage 1:
- `python -m testpilot_ai.android_check`: PASS for launch/dump/wait, scroll, tap, type, no crash (Settings)
- `python -m testpilot_ai.apk_check` with Privacy Friendly Notes 2.2.2: PASS for install, reset, launch, no crash, forced crash detected
- API tried by hand with uvicorn: POST returned 201, GET returned 200
- Fresh clone on Linux (not Windows): `uv sync --locked`, 35 passed, ruff clean

Stage 2:
- Commit `1fd21ea` pushed; `.env.example` holds only a placeholder; no Groq-style key found in git history
- `uv run pytest -q`: 50 passed; `uv run ruff check .`: clean (Windows and a fresh Linux clone)
- Real runs of `python -m testpilot_ai.run_goal` with Groq `openai/gpt-oss-20b`:
  - before the tutorial fix: 1 run, FAIL (correct, no note was made)
  - after the fix: 3 runs, 2 PASS (6 steps each), 1 INCONCLUSIVE

## Not verified
- The saved note was not checked by eye or with a saved list screen
- `tests\fixtures\notes_list_after_pass.xml` in commit `1fd21ea` is really the welcome screen: delete it
- Gemini client: never run against the real API
- Groq limits for this account: not read from the console
- Token use, cost and latency per run: not measured

## Open problem
Run 2 (`tp-fdd97e`): all actions executed, then `nothing matched {'package': ...} in 20s`, most likely in the PASS check after relaunch. Cause unknown. The error does not say what was on screen.

## Known limits
- Typing is printable ASCII only (no Arabic)
- Crash detection does not catch freezes (ANR)
- No loop or stuck detection, only a 12-step limit
- PASS check looks for the exact title once, on a screen with no text field; it has no positive check that this screen is the notes list
- Test setup skips the first-run tutorial by code, so the model is not tested on it
- If the app leaves the screen, code relaunches it
- Screen text is sent to the model provider: fake data only
- API only records requests (in memory, no authentication), not connected to the agent; keep on 127.0.0.1

## Machine and paths
- Windows 11 Pro 26H2, 16 GB RAM, i7-9850H, PowerShell 5.1
- Project: `D:\my_projects\testpilot-ai`
- Android Studio `D:\Android\Studio`, SDK `D:\Android\Sdk`, AVDs `D:\Android\.android\avd`
- uv cache: `D:\apps\caches\uv_cache`
- Python 3.13.7: `D:\apps\python\python_setup\python.exe`
- Start emulator: `D:\Android\Sdk\emulator\emulator.exe -avd testpilot`
- Test APK: `C:\Users\win  11\Downloads\org.secuso.privacyfriendlynotes_105.apk` (package `org.secuso.privacyfriendlynotes`)
- `GROQ_API_KEY` in `.env` (ignored by git)

## Run
- `uv run python -m testpilot_ai.run_goal` (needs the app installed; deletes its data)
- `--provider gemini` uses `GEMINI_API_KEY`
- Step logs: `artifacts\runs\*.jsonl` (ignored by git)

## Project layout
- `src\testpilot_ai\android\screen.py`: XML to `UIElement`; `find`, `find_one`
- `src\testpilot_ai\android\controller.py`: fixed adb actions; `tap_element` refuses a changed element
- `src\testpilot_ai\agent\actions.py`: Pydantic `Action`: tap, type, scroll_down, scroll_up, back, done
- `src\testpilot_ai\agent\model.py`: `GroqModel`, `GeminiModel`
- `src\testpilot_ai\agent\loop.py`: observe, decide, validate, act, log
- `src\testpilot_ai\agent\verify.py`: PASS / FAIL / INCONCLUSIVE from the device
- `src\testpilot_ai\run_goal.py`: the Notes goal end to end
- `src\testpilot_ai\api\app.py`: `POST /tests`, `GET /tests/{id}`
- `src\testpilot_ai\android_check.py`, `apk_check.py`: live checks
- `scripts\capture_fixture.py <name>`: save the current screen as a fixture
- `tests\`: `test_screen.py`, `test_controller.py`, `test_api.py`, `test_agent.py`, `test_model.py`, `fixtures\`
- Dependencies: fastapi, uvicorn, pydantic, python-dotenv; dev: pytest, ruff, httpx2 (versions in `uv.lock`)

## Decisions
- Studio, SDK, AVD and uv folders on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- `find_one` refuses to guess
- The model never decides PASS or FAIL
- Model provider: Groq `openai/gpt-oss-20b` with strict JSON schema
- Stage 2 uses a plain Python loop; add LangGraph when recovery paths need it (to confirm in stage 3)
- Schemas are not final

## Next step (stage 3)
1. Make the timeout error report what was on screen, then reproduce the INCONCLUSIVE run.
2. Run the goal many times and record verdict, steps, time and tokens.
3. Add scenarios that must FAIL, and loop detection.

## Working preferences
- Several related steps per message are fine
- Give only files whose code changes, whole, with exact path, new or replaces, and what each does
- Exact commands, how to check, then wait for output
