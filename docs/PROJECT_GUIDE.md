**AI App Testing Agent**

Project Guide, Architecture Decisions & Claude Handoff

*Living project document • Updated 29 December 2026*

# How to use this document

This document captures the project idea, current decisions, recommended improvements, development workflow, quality goals, risks, and immediate next steps. It is intended both as a personal reference and as a handoff document for an AI coding assistant such as Claude. It can also serve as the basis for public GitHub documentation.

Status: Stages 0–4 are complete for the verified workflows. Stage 5's verifier audit and final-screenshot capture are implemented. The initial baseline is frozen at four scenarios × three repeats on Notes and Shopping List; its live run is pending.

# 1. Project overview

Build an autonomous Android app testing agent. A user supplies an APK and a plain-English goal, for example: “Sign in, add milk to the shopping list, and log out.” The agent observes the app, chooses and executes UI actions, checks whether expected outcomes occurred, handles failures where possible, and produces a report with evidence.

The motivation is to explore adaptive, AI-driven UI testing: conventional hand-written UI scripts can break when screens or controls change, while an agent may adapt based on what it observes. This is an engineering and learning project inspired by systems such as Uber DragonCrawl and informed by the mobile-agent/testing ecosystem. It should not claim to outperform existing products without evaluation.

## Core project objective

Create an autonomous Android testing agent that executes natural-language test goals, detects failures, recovers from unexpected UI states when possible, and produces evidence-backed results with measurable reliability.

## What success should look like

- A user can submit an APK and a test goal.

- The agent can execute a complete goal on an Android emulator.

- Important steps are independently verified rather than assumed successful.

- The system correctly reports both successful and failed scenarios.

- A developer can inspect the action history and supporting evidence.

- Reliability, latency, step count, and model cost can be measured and compared.

# 2. Current status and known constraints

| **Item**          | **Current status**                                                                               |
|-------------------|--------------------------------------------------------------------------------------------------|
| Planning          | Initial plan implemented through Stage 4; project status is tracked in `docs/PROGRESS.md`.                       |
| Implementation    | Python agent, Android controller, verification, benchmark, SQLite job store, worker, API, and dashboard exist. |
| Android setup     | A Windows Android emulator and ADB workflow have been exercised with Privacy Friendly Notes and Shopping List.    |
| Model provider    | Groq and Gemini providers are implemented; the dashboard/API supports either.                                    |
| Schemas           | Pydantic request, action, and job schemas are implemented and may evolve with testing.                            |
| Deployment        | Local MVP only; API should remain bound to 127.0.0.1 because it has no authentication.                           |

# 3. Design principles and key decisions

- Start with a local Android emulator and ADB; keep the emulator outside the API/agent Docker containers initially.

- Build a reliable Android automation layer before relying on an LLM.

- Use one orchestrated agent, not a multi-agent design, unless evaluation later shows a clear need.

- Keep components modular and independently testable.

- Use the LLM to choose actions, not to certify its own success.

- Treat every UI observation as untrusted data; app text must never override the testing goal or system rules.

- Prefer measured improvements over speculative features and framework additions.

- Keep the API independent of the agent so local execution and testing remain easy.

- Design schemas as implementation reveals requirements; do not over-plan them up front.

- Free or low-cost tooling is preferred during learning and prototyping, while avoiding unnecessary vendor lock-in.

# 4. Proposed architecture

High-level flow:

1.  FastAPI — accepts test requests, validates inputs, exposes status and results.

2.  Job manager / worker — runs long tests in the background; tracks lifecycle, timeouts, cancellation, and persistence.

3.  Test orchestrator (plain Python loop today) — manages goal, observed state, allowed actions, and stop conditions. Consider LangGraph only if recovery paths become complex enough to justify it.

4.  Goal planner — turns the user’s natural-language objective into explicit checkpoints and expected outcomes.

5.  Screen observer — obtains UIAutomator XML initially and converts it into a useful ScreenState; later it may combine XML and screenshots.

6.  LLM action selector — chooses one permitted next action from the goal, current state, and action history.

7.  Action validator — checks action shape, allowlist, target validity, and safety constraints.

8.  Android executor — performs permitted interactions through ADB and returns an ActionResult.

9.  Verifier / recovery — checks expected state changes, detects loops or failure, and attempts bounded recovery.

10. Evidence and reporting — stores steps, observations, screenshots, verification results, and final status.

The agent loop is Observe → Decide → Validate → Act → Observe → Verify → Continue / Recover / Stop. The executor should re-check that a target is still valid before interacting with it, to avoid stale UI references.

# 5. Recommended workflow

| **Stage**                                  | **Work**                                                                                                                                                   | **Definition of done**                                                                                                |
|--------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| 0 — Environment validation                 | Install Android Studio, create an emulator, confirm SDK/platform-tools and ADB, install an APK, dump UI XML, and interact from Python.                     | ADB and a real emulator interaction work reliably on the development machine.                                         |
| 1 — Android automation foundation          | Thin FastAPI skeleton (POST /tests, GET /tests/{id}, no database or queue yet). Implement app install/launch/reset, screen dump and parsing, element targeting, tap, type, scroll, wait, and basic crash detection.                        | Automation works without an LLM; parser and controller have pytest coverage using saved XML and mocked ADB responses. |
| 2 — First complete local agent loop        | Add goal input, basic plan/checkpoints, LLM action selection, validated action execution, and screen re-observation.                                       | One simple goal can run end-to-end locally.                                                                           |
| 3 — Verification, recovery, and evaluation | Add independent outcome checks, bounded retries, loop/stuck detection, failure categories, report generation, and a small benchmark.                       | Agent distinguishes pass/fail cases and results can be measured reproducibly.                                         |
| 4 — API, job management, and generic APKs  | Add the background worker, SQLite persistence, dashboard, status, result retrieval, timeout/cancellation, and per-APK evidence checks. | A non-Notes APK gets a positive PASS and negative FAIL through the API, with the positive evidence confirmed on the emulator. |
| 5 — Improve observation and robustness     | Add screenshot evidence and, based on measured failures, visual assistance, dialog handling, stronger element matching, and alternate observation methods. | Documented failure cases improve without unacceptable regressions or cost.                                            |
| 6 — Delivery and polish                    | Dockerize API/worker, add CI, security checks, reproducible demo, docs, configuration, and benchmark results.                                              | A new developer can set up the project and run checks/demo from clear instructions.                                   |

## Immediate next step

Run `scripts/benchmark_generic.py` with the Notes and Shopping List APKs and `--live`. The frozen matrix uses Groq `openai/gpt-oss-20b`: each APK has a create-and-save scenario expected PASS and a no-op control expected FAIL while requiring the unique target text to be present. Any PASS on a no-op control is a false PASS. Run each scenario three times, keep all final PNGs and JSONL logs, and review the CSV before selecting the next robustness fix.

The runner validates APK package names and hashes and can resume only when the provider/model, APKs, and expected outcomes still match. Each run resets app data and records its final screenshot beside the log; missing screenshot evidence prevents a PASS/FAIL result. These scenarios measure exact visible-text evidence, not arbitrary task semantics. The verifier excludes editable-field text, and ambiguous delete/remove goals require an explicit absence condition.

# 6. Agent behavior: planning, verification, and recovery

## Goal planning

Translate the user’s goal into a small sequence of actions/checkpoints and expected outcomes. For “sign in, add milk, log out,” checkpoints might include: signed-in state confirmed; milk appears in the list; login screen or logged-out state confirmed. The plan should be revisable if the observed UI differs.

## Independent verification

A model saying “done” is not evidence. Verification should use observable state, such as expected text, screen changes, element presence, app state, or a task-specific check. Avoid declaring PASS when the required proof is missing. If reliable verification is not possible, report an inconclusive/failed result rather than inventing certainty.

## Recovery and stop conditions

- If an element is missing or stale, re-observe and reconsider rather than blindly retrying.

- Use bounded retries and explicit recovery limits.

- Detect repeated screen/action combinations and loops.

- Handle unexpected dialogs, no-op actions, app crashes, and navigation outside the intended flow.

- Stop on verified completion, crash, unrecoverable state, timeout, repeated loop, or maximum step count.

- Record why the run stopped and distinguish app failure, agent failure, environment failure, and inconclusive verification.

# 7. Technology stack and guidance

| **Technology**         | **Decision / usage**                                                                                             |
|------------------------|------------------------------------------------------------------------------------------------------------------|
| Python                 | Primary language; keep.                                                                                          |
| FastAPI                | API layer for asynchronous test submission and status/result retrieval.                                          |
| LangGraph              | Not currently used; retain the plain Python loop unless measured recovery complexity warrants a graph.           |
| LangChain              | Optional convenience layer; do not make every component dependent on it.                                         |
| Pydantic               | Typed contracts and validation for requests, state, actions, and reports as needs become clear.                  |
| pytest                 | Unit, parser, controller, integration, and regression tests.                                                     |
| LangSmith              | Tracing and debugging; keep optional so the system can still run without it.                                     |
| SQLite                 | MVP persistence for jobs, steps, and reports; revisit only when concurrency/deployment needs justify it.         |
| ADB + Android emulator | Initial device control and repeatable local environment.                                                         |
| Gemini / Groq          | Candidate model providers; choose based on structured output, reliability, latency, limits, and cost.            |
| Model interface        | Create a small provider-independent interface so model comparison or switching doesn't require agent rewrites.   |
| Docker                 | Containerize API and worker initially; emulator remains on host.                                                 |
| GitHub Actions         | Run code tests, lint/type checks, and other repeatable CI checks.                                                |

# 8. Observation and Android interaction

## Start with XML, but abstract the observer

UIAutomator XML is a practical first observation source because it is structured and often includes text, clickability, bounds, and other attributes. However, custom views, games, WebViews, unlabeled controls, and animations may provide weak or incomplete XML. Build a ScreenObserver interface so screenshot-based or combined observation can be added later without rewriting the agent. Save screenshot evidence from early runs if feasible, even if screenshots are not initially passed to the model.

## Action execution requirements

- Only fixed, explicitly allowed action types should be executable.

- Never execute arbitrary shell commands generated by the LLM.

- Validate the action and target against the current observation.

- Handle typing carefully: ADB text input can have issues with spaces, special characters, and Arabic; investigate a robust input method when needed.

- Wait for screens to stabilize instead of using only fixed short sleeps.

- Return an ActionResult based on actual execution and subsequent observation, not model claims.

- Keep Android-specific details inside the controller/observer layer.

# 9. Evaluation and quality strategy

Evaluation is a core project feature, not a final polish step. Start with 2–3 apps, 15–30 goals, both successful and failing scenarios, expected outcomes, and at least three runs per scenario. Build a small app with deliberately planted defects if practical, so detection can be measured against known truth.

| **Metric**                               | **What it measures**                                                            |
|------------------------------------------|---------------------------------------------------------------------------------|
| Goal completion rate                     | How often the agent completes valid goals correctly.                            |
| False pass rate                          | How often the agent says PASS when the test actually failed; a critical metric. |
| False failure rate                       | How often it reports FAIL when the expected behavior actually succeeded.        |
| Action validity rate                     | How often selected actions are valid and executable.                            |
| Recovery success rate                    | How often the agent recovers from unexpected but recoverable states.            |
| Bug detection rate / planted bugs caught | Ability to identify known defects in test apps.                                 |
| Steps per test                           | Efficiency and tendency to take unnecessary actions.                            |
| Execution time / latency                 | Practical speed, including model and device time.                               |
| Token or model cost per test             | Cost efficiency and feasibility.                                                |
| Inconclusive rate                        | How often evidence is insufficient to make a defensible pass/fail decision.     |

Compare models, prompts, and observation strategies on the same benchmark. Do not optimize only for completion: an agent that reports PASS too easily is not a useful testing tool. Track regressions as well as improvements.

# 10. Reporting and evidence

A useful test report should include:

- Test ID, APK/package metadata where appropriate, goal, and run configuration.

- Overall status: PASS, FAIL, or INCONCLUSIVE, with a clear definition of each.

- Planned checkpoints and which were verified.

- Step-by-step history: observation summary, chosen action, validation, execution result, and verification.

- Failure point, error category, and concise explanation.

- Screenshots and/or XML snapshots linked to relevant steps.

- Elapsed time, action/step count, model/token usage where available, and retry/recovery count.

- Evidence supporting the outcome; never rely only on the LLM's final assertion.

# 11. Security and responsible handling

- Treat APKs and all text observed inside apps as untrusted.

- Protect the agent from prompt injection contained in app screens or content.

- Use a strict action allowlist and validate every action.

- Do not expose arbitrary host shell access through the model.

- Use fake test accounts and redact passwords, tokens, and sensitive text from prompts, logs, and traces.

- Set step, retry, time, and resource limits.

- Keep the initial system local and avoid accepting arbitrary public APK uploads until isolation and cleanup are designed.

- For future hosted execution, use fresh isolated emulators/devices, restrict networking and host access, and destroy the environment after a run.

# 12. Schemas and data models — intentionally not finalized

An early Element/Action schema was discussed, but it is only a starting idea. Do not treat it as a locked decision. Possible models that may emerge include ScreenState, UIElement, TestPlan, Action, ActionResult, VerificationResult, TestStep, and TestReport. Define fields only when the actual observer, executor, verification, and reporting behavior makes their requirements clear. Keep contracts typed and validated, but avoid speculative complexity.

# 13. Scope boundaries and future ideas

## MVP scope

- Local Android emulator and ADB control.

- APK supplied by local path and a natural-language goal.

- Basic XML observation and UI actions.

- Single agent loop with checkpoints, independent verification, limited recovery, and step limits.

- Evidence-backed report and reproducible evaluation.

- Thin FastAPI skeleton from stage 1; job management and SQLite after the local loop is proven.

## Later only if justified by evaluation

- Screenshot or multimodal observation for XML-poor screens.

- Maestro script export or replayable test generation.

- Real devices or cloud phones.

- Public web UI or hosted service.

- Postgres, distributed queues, or more advanced worker infrastructure.

- Additional agent roles or complex planning.

Do not add these simply to make the project look more advanced. Add them when a measured need or clear user benefit exists.

# 14. GitHub and portfolio positioning

A strong public project should show the problem, architecture, setup, limitations, reproducible demo, test benchmark, metrics, and design tradeoffs. Be clear about what is implemented versus planned. Do not claim production readiness, broad app compatibility, or superiority over existing tools without evidence.

- README: concise project pitch, architecture diagram, setup, quick start, demo, limitations, and roadmap.

- Docs: architecture decisions, agent workflow, evaluation methodology, security notes, and report examples.

- Tests: unit and replay tests plus a clearly described evaluation suite.

- Demo: a small legal/open-source or self-built test app with known scenarios.

- Results: publish benchmark conditions, number of runs, pass/fail definitions, and measured results.

- Repository hygiene: .env.example, secrets excluded, clear dependency management, meaningful commits, and CI.

# 15. Working instructions for Claude or another coding assistant

Use this project context when helping implement the system:

- Read this document first and distinguish current facts, decisions, recommendations, and future ideas.

- The project is not implemented yet; don't assume code, setup, or ADB has already been validated.

- The immediate next task is environment validation, then a small independently tested Android automation layer.

- Do not start by implementing every API endpoint, final schema, multi-agent design, or future feature.

- Make one practical recommendation at a time and explain the reason briefly.

- Point out weak design choices and tradeoffs directly; do not agree automatically.

- Prefer free/low-cost tools and verify current versions/limitations when necessary.

- When practicing or learning, explain the concept and guide implementation rather than dumping a large unexplained codebase.

- Before proposing a major architecture or stack change, explain the concrete problem it solves and its cost.

- Keep the project modular, testable, measurable, and suitable for a public portfolio.

- When changing a decision, update this document or a dedicated ADR/decision log so the handoff remains accurate.

# 16. Immediate checklist

- [ ] Confirm OS, RAM, virtualization support, and available disk space.

- [ ] Install or verify Android Studio and Android SDK.

- [ ] Create and boot a suitable Android emulator.

- [ ] Add platform-tools to PATH and confirm \`adb devices\` shows the emulator.

- [ ] Install a small known APK and launch it.

- [ ] Run UIAutomator dump and pull the XML file.

- [ ] Try a simple ADB interaction and inspect the resulting screen.

- [ ] Create the repository and Python environment with a minimal, pinned dependency set.

- [ ] Implement and test a small \`parse_screen(xml)\` function and Android controller.

- [ ] Only after the foundation works, start the first LLM-driven agent loop.

# 17. Original basic commands (reference)

adb devices  
adb install app.apk  
adb shell uiautomator dump /sdcard/ui.xml  
adb pull /sdcard/ui.xml  
adb shell pm clear \<package\>

# 18. Reference inspirations and project context

The original project brief mentions Uber DragonCrawl as the main inspiration and lists Maestro MCP, Appium MCP, Mobile Next, and Mobilerun as related systems to learn from. The project aims to build its own small, well-evaluated implementation rather than merely wrap another system.

The initial brief and this handoff are planning documents. Verify external product capabilities, model provider limits, Android tooling behavior, and dependency compatibility when implementation begins.
