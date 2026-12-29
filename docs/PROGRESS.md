# Progress

Last updated: 30 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.

## Current stage
Stage 2 (first complete local agent loop): DONE.
Stage 3 (verification, recovery, evaluation): DONE.
Stage 4 (API, job management, dashboard, generic APK support): DONE; verified with Privacy Friendly Shopping List through the live API and emulator.
Stage 5 (observation robustness): verifier audit and screenshot capture are implemented; the planned 12-run baseline was intentionally deferred and is not claimed as completed.
Stage 6 (delivery and polish): CI workflow, Dockerfile, Compose configuration, and project documentation are in place; local tests and Ruff pass. Container validation was not authorized, so Docker deployment is not runtime-verified.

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

Stage 4, Notes workflow:
- Historical live API submission returned HTTP 202; the serialized worker completed a Notes goal with PASS.
- Verification found the expected title exactly once on the Notes list: 10 steps, 83.527 seconds, 6,429 tokens.
- Dashboard/API status polling returned HTTP 200. SQLite persistence, worker serialization, restart recovery, cancellation, and timeout are covered by fake-runner tests.

Generic APK support (current work):
- Direct API requests may supply a package and evidence string; the dashboard now accepts only the APK path and goal and infers those details.
- The worker installs and launches that package; the API verifier checks the requested evidence on its screen rather than the Notes list.
- Focused fake-model/mocked-ADB and API/store tests pass; Ruff is clean for changed Python files.
- The existing SQLite job was preserved by migration and still records its Notes package, expected text, and PASS verdict.
- The first live Shopping List API run (`a323ba33-5313-40bc-a62e-5220136384d2`) tapped the first-run `SKIP` control, then ended INCONCLUSIVE after `UI dump failed: ERROR: could not get idle state.` It took one step and did not verify list creation.
- A second live run using Groq (`83193829-6a52-4bc1-9066-5e167926f0dd`) spent five steps on the onboarding tutorial, then ended INCONCLUSIVE with the same UIAutomator idle-state error (60.825s, 4,560 tokens). It did not verify list creation.
- After adding deterministic tutorial skipping, run `55767e91-4e21-40af-bab2-3c6b6f2933b9` skipped onboarding but ended INCONCLUSIVE before the first agent step (47.068s, 0 tokens) with the same UIAutomator error.
- The Notes PASS (`79f09217-d9f3-4398-a252-86002cf77878`) is an earlier historical job; it is not evidence for the Shopping List APK.
- The dashboard now accepts only an APK path and a goal. Package name is read from the APK, and exact evidence is inferred from a goal phrase such as `named Pilot7731`; goals without an inferable evidence string are rejected rather than guessed.
- The dashboard separates the latest run from collapsed earlier runs so an old Notes PASS is not presented as the result of a new APK test.
- New dashboard jobs now default to Groq; direct API requests can still choose Gemini.
- Recognized first-run tutorials with a visible Skip and Next control are skipped before the model starts.
- A live controller check confirmed the idle-timeout fallback returns a fresh Shopping List hierarchy (17 nodes, including `You don't have any shopping lists` and `Shopping List`).
- The first post-fallback positive attempt (`3a853a2c-c66b-4c93-9c51-e93582bdd295`) ended FAIL because the model emitted a `type` action with an element index that the action schema rejected; the mismatch was fixed before the verified reruns.
- The action contract now permits an optional index for `type` only when it identifies a focused, enabled `EditText`; unrelated indices are refused.
- Positive live API run (`29fad8d9-a4f0-43c5-9a2a-607b96ea84b7`): PASS; `Pilot7731` was visible on the emulator after the run (7 steps, 80.382s, 5,113 tokens).
- Negative live API run (`70814ebd-0d53-462b-bd8e-5e4c27cb27dc`): FAIL as expected; the agent did not create the list, and fresh emulator observation showed only `You don't have any shopping lists` and `Shopping List` (5 steps, 83.760s, 1,387 tokens).
- Latest validation: `uv run pytest -q` passed (98 tests) and `uv run ruff check .` passed.

Stage 5 pre-baseline verifier audit:
- Confirmed a real gap: generic verification counted text inside an `EditText` as evidence. It now excludes editable fields; focused tests cover editable and read-only text.
- Live unsaved-draft run (`480d4e01-bceb-4367-8e99-eb0408efb1b6`): the model typed `Pilot7731`, did not press OKAY, and finished on the form. The job ended FAIL because the text was absent from saved/read-only evidence; the emulator list overview remained empty (4 steps, 81.936s, 2,793 tokens). The first attempt (`7e60f7ec-f6d6-4906-a83f-6654bbb3a403`) was INCONCLUSIVE before any steps because the emulator was disconnected.
- App data is cleared with `device.reset(package)` before launch; a regression test verifies reset precedes launch, so API jobs do not inherit prior app data through this path.
- Confirmed the API previously defaulted all inferred text to “present,” including destructive goals. It now infers absence only from explicit absence language and rejects ambiguous delete/remove goals; direct API callers can set `expect_text_present` explicitly. Dashboard guidance was updated.
- Latest validation: `uv run pytest -q` passed (104 tests) and `uv run ruff check .` passed.

Stage 5 screenshot evidence and evaluation:
- Every agent run now attempts to save a fresh final PNG beside its JSONL log. The final log entry records its path; if capture fails, a would-be PASS/FAIL is changed to INCONCLUSIVE.
- A live emulator smoke check captured a 61,570-byte PNG with a valid signature. This checked capture and transfer; it was not a task-run screenshot.
- The proposed baseline was four scenarios, three repeats each (12 runs), all with Groq `openai/gpt-oss-20b`. Notes and Shopping List each have a create-and-save scenario expected PASS and a no-op control expected FAIL while requiring that run's unique target text to be present. A PASS on either no-op control is counted as a false PASS.
- `scripts/benchmark_generic.py` checks the APK package names, records APK SHA-256 hashes, and writes per-run JSONL, final PNG, and resumable CSV metrics. Resume rejects changes to provider/model, APK, package, or expected outcome.
- The first live baseline attempt was halted after its first Notes create/save case. Groq returned HTTP 429 (100/100 daily requests used); that case ended INCONCLUSIVE after 11 steps and 167.239 seconds (7,079 tokens), with a final PNG saved. This is an environment/provider-limit observation, not a task baseline result. The next case had started but was stopped before it produced a result.
- The runner now stops on HTTP 429 and `--resume` will rerun a quota-limited row instead of counting it as a completed scenario. Use a fresh output directory for a clean baseline attempt, or resume after the provider quota resets.
- Latest validation after screenshot capture and baseline-runner changes: `uv run pytest -q` passed (106 tests), `uv run ruff check .` passed, and Pylance reported no syntax errors in the new runner.
- The user chose not to continue the reliability evaluation. The baseline remains incomplete by decision; no Stage 5 reliability rate is claimed.

Stage 6 delivery:
- Added a GitHub Actions workflow for locked dependency installation, pytest, and Ruff. The same local test and lint commands pass (106 tests).
- Added Dockerfile and Compose configuration with Android SDK tools, a persistent artifacts volume, a read-only APK mount, and a host ADB server connection.
- The user denied the Docker validation command; no build or Compose validation was performed. Do not describe the container deployment as verified.
- README now documents setup, operation, security notes, project structure, and the intentionally deferred evaluation.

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

The Unicode run took about 248 seconds and used 9,169 tokens. `Action` validation now rejects unsupported typing before it reaches ADB. Full pytest passes (78 passed); Ruff and Pylance diagnostics are clean.

The benchmark script supports `--resume`: it checks provider and saved-title expectations in recorded JSONL files, recalculates rows against current scenario expectations, skips recorded runs, and saves the CSV after every new run. Final results are in `artifacts\benchmark\results.csv`.

## Known limits
- Typing is printable ASCII only (no Arabic)
- Crash detection does not catch freezes (ANR)
- Loop detection stops repeated screen/action pairs; still bounded by the 12-step limit
- The CLI PASS check confirms the Notes list and expected title. API jobs require exact visible-text/content-description evidence (inferred from the goal in the dashboard); this does not prove arbitrary task semantics.
- Generic API evidence ignores text in `EditText` fields, but exact text elsewhere still does not prove arbitrary task semantics.
- Test setup skips the first-run tutorial by code, so the model is not tested on it
- If the app leaves the screen, code relaunches it
- Screen text is sent to the model provider: fake data only
- API has no authentication; keep it bound to 127.0.0.1
- Running cancellation and timeout are cooperative and take effect at the next safe checkpoint; an in-flight ADB or model call must return first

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
- `uv run uvicorn testpilot_ai.api.app:app --host 127.0.0.1 --port 8000 --workers 1` starts the local API/dashboard at `http://127.0.0.1:8000/`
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
- `src\testpilot_ai\api\job_store.py`: SQLite jobs, status transitions, and counts
- `src\testpilot_ai\api\worker.py`: one serialized worker, recovery of interrupted jobs, cancellation, timeout, and target-APK runner
- `src\testpilot_ai\api\dashboard.py`: local dashboard HTML, job submission, counts, and recent results
- `src\testpilot_ai\android_check.py`, `apk_check.py`: live checks
- `scripts\capture_fixture.py <name>`: save the current screen as a fixture
- `tests\`: screen/controller, verifier, API, worker, APK, action-loop, model, and fixture tests
- Dependencies: fastapi, uvicorn, pydantic, python-dotenv; dev: pytest, ruff, httpx2 (versions in `uv.lock`)

## Decisions
- Studio, SDK, AVD and uv folders on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- `find_one` refuses to guess
- The model never decides PASS or FAIL
- Model provider: Groq `openai/gpt-oss-20b` with strict JSON schema
- Stage 2 uses a plain Python loop; add LangGraph when recovery paths need it (to confirm in stage 3)
- Schemas are not final

## Project status
The implementation and documentation scope is complete. The planned Stage 5 reliability baseline was intentionally deferred, so no broad reliability claim is made. The container configuration is present but unverified. There is no remaining required code task for the agreed scope.

## Working preferences
- Several related steps per message are fine
- Give only files whose code changes, whole, with exact path, new or replaces, and what each does
- Exact commands, how to check, then wait for output
