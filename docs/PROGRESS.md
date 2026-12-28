# Progress

Last updated: 28 December 2026

## Goal
TestPilot AI: an agent that tests Android apps from an APK and a plain-English goal.
Stage 0 is done when a Python script taps something on the emulator and a fresh clone passes `uv sync`, pytest and ruff.

## Current stage
0: environment check (in progress). Chat name: "Stage 0 - Setup (2)".

## Done and verified
- `D:\Android\Studio\bin\studio64.exe` exists (Android Studio Rabbit 3, 2026.2.3 Patch 1)
- `D:\Android\Sdk\platform-tools\adb.exe` and `D:\Android\Sdk\emulator\emulator.exe` exist
- `ANDROID_AVD_HOME` = `D:\Android\.android\avd`
- Emulator `testpilot` (port 5554, Pixel 6, 1080x2400) booted to the home screen, then was stopped (screenshot)

## Done, not verified by output
- `ANDROID_HOME`, `ANDROID_USER_HOME` and user Path (platform-tools, emulator) set by script
- Windows Hypervisor Platform enabled, PC restarted
- Old Studio in `C:\Program Files\Android\Android Studio` uninstalled during the D: install
- System image chosen: API 35, Google APIs, x86_64 (translated ABI arm64-v8a)

## Not done
- `emulator -accel-check`, `emulator -list-avds`, `adb devices`
- Repository, Python project, GitHub
- No code written

## Machine and paths
- Windows 11 Pro 26H2, 16 GB RAM, i7-9850H, PowerShell 5.1
- Free space: D: was 123 GB during setup; C: was about 8 GB before moving Studio (now unknown)
- Project: `D:\my_projects\testpilot-ai`
- Android files: `D:\Android`
- Installer (can be deleted): `D:\Downloads\android-studio-rabbit3-patch1-windows.exe`

## Decisions
- Studio, SDK and AVD on D: because C: is small
- Google APIs image, not Google Play (Play images do not allow `adb root`)
- FastAPI thin skeleton from stage 1; job management later
- Local emulator controlled by adb; one LangGraph agent
- Schemas are not final
- Model provider not chosen (Gemini or Groq)

## Remaining setup plan (as requested)
2. Repository:
   - One PowerShell 5.1 command block that creates the folders and files for stages 0 and 1 only. It must not overwrite existing files and must work with `uv init`.
   - Include `.github\copilot-instructions.md`, `docs\PROJECT_GUIDE.md`, `docs\PROGRESS.md`. Osama already has these three files: ask where he saved them, then give copy commands.
   - git from the start, uv with `pyproject.toml` and lock file, pytest, ruff, `.gitignore`, `.env.example`, README, then GitHub.
3. Check: a Python script taps something on the emulator, and a fresh clone passes `uv sync`, pytest and ruff.

## Open problems
- Internet and power cut once during the image download. Data use matters: state download sizes first.

## Next step
Start `testpilot` in Device Manager, then run in a new PowerShell:

```powershell
emulator -accel-check
emulator -list-avds
adb devices
```

Expected: WHPX usable, `testpilot`, `emulator-5554   device`.

## Working preferences
- One step at a time: why in one or two lines, exact commands, how to check, then wait for output
- Files: full content, exact path, new or replaces which file
- Used `/caveman` style during setup
