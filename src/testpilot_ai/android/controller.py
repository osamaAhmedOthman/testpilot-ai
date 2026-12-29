"""The only place that talks to adb. Every command is a fixed, validated action."""

import re
import shlex
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from testpilot_ai.android.screen import UIElement, find, find_one, parse_screen

from .uiautomator_dump import UiAutomatorDumpError, dump_without_idle_wait

DEVICE_DUMP = "/sdcard/testpilot_dump.xml"
DEVICE_SCREENSHOT = "/sdcard/testpilot_final.png"
_PACKAGE = re.compile(r"[A-Za-z]\w*(\.[A-Za-z]\w*)+", re.ASCII)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class AdbError(RuntimeError):
    """An adb command failed."""


def run_adb(args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["adb", *args],
            capture_output=True,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise AdbError(f"could not run adb {args}: {error}") from error
    output = result.stdout + result.stderr
    if result.returncode != 0:
        raise AdbError(f"adb {args} failed: {output.strip()}")
    return output


def _check_package(package: str) -> str:
    if not _PACKAGE.fullmatch(package):
        raise ValueError(f"invalid package name: {package!r}")
    return package


def validate_package_name(package: str) -> str:
    return _check_package(package)


class AndroidController:
    def __init__(
        self,
        serial: str = "emulator-5554",
        runner: Callable[[list[str]], str] = run_adb,
    ) -> None:
        self.serial = serial
        self._runner = runner

    def _adb(self, *args: str) -> str:
        return self._runner(["-s", self.serial, *args])

    # App lifecycle

    def install(self, apk: Path) -> None:
        if apk.suffix.lower() != ".apk" or not apk.is_file():
            raise ValueError(f"not an APK file: {apk}")
        output = self._adb("install", "-r", str(apk.resolve()))
        if "Success" not in output:
            raise AdbError(f"install failed: {output.strip()}")

    def launch(self, package: str) -> None:
        _check_package(package)
        output = self._adb(
            "shell",
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.LAUNCHER",
            package,
        )
        lines = output.strip().splitlines()
        component = lines[-1].strip() if lines else ""
        if not component.startswith(f"{package}/"):
            raise AdbError(f"no launcher activity for {package}: {output.strip()}")
        output = self._adb("shell", "am", "start", "-W", "-n", shlex.quote(component))
        if "Error" in output:
            raise AdbError(f"launch failed: {output.strip()}")

    def stop(self, package: str) -> None:
        self._adb("shell", "am", "force-stop", _check_package(package))

    def reset(self, package: str) -> None:
        """Delete the app's data."""
        output = self._adb("shell", "pm", "clear", _check_package(package))
        if "Success" not in output:
            raise AdbError(f"reset failed: {output.strip()}")

    # Observation

    def dump_screen(self, attempts: int = 3) -> list[UIElement]:
        output = ""
        for _ in range(attempts):
            # Remove the old file so a failed dump can't return a stale screen.
            self._adb("shell", "rm", "-f", DEVICE_DUMP)
            output = self._adb("shell", "uiautomator", "dump", DEVICE_DUMP)
            if "dumped to" in output:
                return parse_screen(self._adb("exec-out", "cat", DEVICE_DUMP))
            if "could not get idle state" in output.casefold():
                try:
                    return parse_screen(dump_without_idle_wait(self._adb))
                except UiAutomatorDumpError as error:
                    raise AdbError(
                        f"UIAutomator idle-timeout fallback failed: {error}"
                    ) from error
            time.sleep(1)
        raise AdbError(f"UI dump failed: {output.strip()}")

    def capture_screenshot(self, path: Path) -> Path:
        """Pull a fresh PNG of the current emulator screen to the host."""
        if path.suffix.lower() != ".png":
            raise ValueError("screenshot path must end in .png")
        destination = path.resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()
        self._adb("shell", "rm", "-f", DEVICE_SCREENSHOT)
        self._adb("shell", "screencap", "-p", DEVICE_SCREENSHOT)
        self._adb("pull", DEVICE_SCREENSHOT, str(destination))
        try:
            screenshot = destination.read_bytes()
        except OSError as error:
            raise AdbError(
                f"could not read captured screenshot {destination}: {error}"
            ) from error
        if not screenshot.startswith(_PNG_SIGNATURE):
            raise AdbError(
                f"ADB returned invalid PNG screenshot data for {destination}"
            )
        return destination

    def wait_for(self, timeout: float = 10, **criteria: object) -> list[UIElement]:
        """Dump until something matches. Return the whole screen."""
        deadline = time.monotonic() + timeout
        while True:
            screen = self.dump_screen()
            if find(screen, **criteria):
                return screen
            if time.monotonic() >= deadline:
                visible = [
                    element.text or element.content_desc or element.resource_id
                    for element in screen
                    if element.text or element.content_desc or element.resource_id
                ]
                screen_text = ", ".join(dict.fromkeys(visible)) or "<empty screen>"
                raise TimeoutError(
                    f"nothing matched {criteria} in {timeout}s; "
                    f"screen showed: {screen_text}"
                )
            time.sleep(0.5)

    # Actions

    def tap(self, **criteria: object) -> UIElement:
        """Look at the screen again, then tap the single matching element."""
        element = find_one(self.dump_screen(), **criteria)
        self._tap_center(element)
        return element

    def tap_element(self, expected: UIElement) -> UIElement:
        """Tap an element seen earlier, only if it is still there unchanged.

        The dump position (index) is ignored because it shifts between dumps.
        """
        element = find_one(
            self.dump_screen(),
            text=expected.text,
            resource_id=expected.resource_id,
            class_name=expected.class_name,
            package=expected.package,
            content_desc=expected.content_desc,
            bounds=expected.bounds,
        )
        self._tap_center(element)
        return element

    def _tap_center(self, element: UIElement) -> None:
        left, top, right, bottom = element.bounds
        if not element.enabled or right <= left or bottom <= top:
            raise AdbError(f"element cannot be tapped: {element}")
        x, y = element.center
        self._adb("shell", "input", "tap", str(x), str(y))

    def type_text(self, text: str) -> None:
        """Type into the focused field. Printable ASCII only."""
        if not text or not all(" " <= char <= "~" for char in text):
            raise ValueError("text must be non-empty printable ASCII")
        if "%s" in text:
            raise ValueError("adb reads '%s' as a space, so it cannot be typed")
        # adb shell goes through the device's shell, so the text must be quoted.
        self._adb("shell", "input", "text", shlex.quote(text.replace(" ", "%s")))

    def scroll(self, direction: str = "down") -> None:
        if direction not in ("down", "up"):
            raise ValueError("direction must be 'down' or 'up'")
        screen = self.dump_screen()
        width = max(element.bounds[2] for element in screen)
        height = max(element.bounds[3] for element in screen)
        start, end = height * 7 // 10, height * 3 // 10
        if direction == "up":
            start, end = end, start
        x = str(width // 2)
        self._adb("shell", "input", "swipe", x, str(start), x, str(end), "300")

    def back(self) -> None:
        self._adb("shell", "input", "keyevent", "4")

    # Crash detection (Java and native crashes, not freezes/ANRs)

    def clear_crashes(self) -> None:
        self._adb("logcat", "-b", "crash", "-c")

    def crashed(self, package: str) -> bool:
        name = re.escape(_check_package(package))
        log = self._adb("logcat", "-b", "crash", "-d")
        pattern = rf"Process: {name}(:\S+)?, PID|>>> {name}(:\S+)? <<<"
        return re.search(pattern, log) is not None
