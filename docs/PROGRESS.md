# Progress

Last updated: 29 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.

## Current stage
Stage 2 (first complete local agent loop): DONE.
Stage 3 (verification, recovery, evaluation): DONE.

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
- Groq limits for this account: not read from the console

## Open problem
An earlier Groq INCONCLUSIVE run did not reproduce; a follow-up real run passed. Timeout errors now include visible screen evidence.

The first benchmark completed 15 runs: 5 PASS, 4 FAIL, 6 INCONCLUSIVE, with 2 false PASS under its original verifier.
- `do_not_save` is a PASS expectation when the title is absent; a saved title is a failed outcome.
- `do_nothing` now expects the title to remain absent.
- `save it to Mars` was not verifiable from the Notes list. It was replaced with a non-ASCII-title scenario, which is expected to FAIL because the controller currently only types printable ASCII.
- Groq hit its 100 requests/day limit; another response failed strict JSON parsing.

The corrected Gemini benchmark completed all five scenarios three times (15 runs): 10 PASS, 4 FAIL, 1 INCONCLUSIVE, 0 false PASS, and 1 false FAIL. Each row records verdict, category, steps, elapsed time, and token counts. The INCONCLUSIVE run was caused by a Gemini HTTP 503 high-demand response. One `do_not_save` run returned FAIL because the title was present when it should have been absent; this is a real agent-task failure, not a false PASS. The unsupported-Unicode scenario failed as expected in all three runs.

The Unicode run took about 248 seconds and used 9,169 tokens. `Action` validation now rejects unsupported typing before it reaches ADB. Full pytest passes (67 passed); Ruff and Pylance syntax checks are clean.

The benchmark script supports `--resume`: it checks provider and saved-title expectations in recorded JSONL files, recalculates rows against current scenario expectations, skips recorded runs, and saves the CSV after every new run. Final results are in `artifacts\benchmark\results.csv`.

## Known limits
- Typing is printable ASCII only (no Arabic)
- Crash detection does not catch freezes (ANR)
- Loop detection stops repeated screen/action pairs; still bounded by the 12-step limit
- PASS check confirms the Notes list and verifies expected title presence/absence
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
- Provider keys are stored in `.env` (ignored by git); `.env.example` documents `GROQ_API_KEY` and `GEMINI_API_KEY`

## Run
- `uv run python -m testpilot_ai.run_goal` (needs the app installed; deletes its data)
- `--provider gemini` uses `GEMINI_API_KEY`; Gemini API integration is implemented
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

## Next step (stage 4)
Build API job management as described in `docs\PROJECT_GUIDE.md`: persist submitted tests in SQLite, execute them asynchronously, and expose status and result retrieval (including PASS, FAIL, and INCONCLUSIVE). Then connect the dashboard to those jobs so it can show in-progress and completed totals, followed by goal submission and per-run details.

## Working preferences
- Several related steps per message are fine
- Give only files whose code changes, whole, with exact path, new or replaces, and what each does
- Exact commands, how to check, then wait for output
