# TestPilot AI

Agent that tests Android apps from an APK and a plain-English goal.

Status: stage 3 (verification, recovery, evaluation) in progress.

## Model provider

Copy `.env.example` to `.env` and set the API key for the provider you want to use.
Keep `.env` private; it is excluded from Git.

Run with Groq (default):

    uv run python -m testpilot_ai.run_goal

Run with Gemini:

    uv run python -m testpilot_ai.run_goal --provider gemini

## Check

    uv sync
    uv run pytest
    uv run ruff check .
