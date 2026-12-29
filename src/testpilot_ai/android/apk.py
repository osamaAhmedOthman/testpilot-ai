"""Read APK metadata using the Android SDK already installed for adb."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from .controller import validate_package_name


class ApkMetadataError(RuntimeError):
    """APK package metadata could not be read."""


def _version_key(path: Path) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", path.parent.name))


def _find_aapt2() -> Path:
    executable = shutil.which("aapt2")
    if executable is not None:
        return Path(executable)

    sdk_roots: list[Path] = []
    for variable in ("ANDROID_SDK_ROOT", "ANDROID_HOME"):
        root = os.environ.get(variable)
        if root:
            sdk_roots.append(Path(root))
    adb = shutil.which("adb")
    if adb is not None:
        sdk_roots.append(Path(adb).resolve().parent.parent)

    executable_name = "aapt2.exe" if os.name == "nt" else "aapt2"
    candidates = [
        build_tools / executable_name
        for root in sdk_roots
        for build_tools in (root / "build-tools").glob("*")
        if (build_tools / executable_name).is_file()
    ]
    if not candidates:
        raise ApkMetadataError(
            "could not find aapt2; add Android SDK platform-tools to PATH "
            "or set ANDROID_SDK_ROOT"
        )
    return max(candidates, key=_version_key)


def package_name_from_apk(apk_path: Path) -> str:
    if apk_path.suffix.lower() != ".apk" or not apk_path.is_file():
        raise ApkMetadataError(f"not an existing APK file: {apk_path}")
    try:
        result = subprocess.run(
            [str(_find_aapt2()), "dump", "packagename", str(apk_path.resolve())],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ApkMetadataError(f"could not read APK package name: {error}") from error
    if result.returncode != 0:
        raise ApkMetadataError(
            f"aapt2 could not read APK package name: "
            f"{(result.stdout + result.stderr).strip()}"
        )
    try:
        return validate_package_name(result.stdout.strip())
    except ValueError as error:
        raise ApkMetadataError(
            f"aapt2 returned an invalid package name: {result.stdout.strip()!r}"
        ) from error
