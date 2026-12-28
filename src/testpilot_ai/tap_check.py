"""Stage 0 check: tap one item in Settings and verify the next screen."""

import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

SERIAL = "emulator-5554"
DUMP_PATH = "/sdcard/tap_check.xml"
TARGET = "Network & internet"
EXPECTED = "Airplane mode"  # only on the page opened by the tap


def adb(*args: str) -> str:
    result = subprocess.run(
        ["adb", "-s", SERIAL, *args],
        capture_output=True,
        check=False,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"adb {args} failed: {result.stderr or result.stdout}")
    return result.stdout


def read_screen() -> dict[str, str]:
    """Return {text: bounds} for the current screen, or {} if the dump failed."""
    adb("shell", "rm", "-f", DUMP_PATH)  # never read an old dump
    if "dumped" not in adb("shell", "uiautomator", "dump", DUMP_PATH):
        return {}
    return parse_screen_xml(adb("shell", "cat", DUMP_PATH))


def parse_screen_xml(xml: str) -> dict[str, str]:
    """Return text-to-bounds entries that contain both attributes."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return {}

    elements: dict[str, str] = {}
    for node in root.iter("node"):
        text = node.get("text")
        bounds = node.get("bounds")
        if text and bounds:
            elements[text] = bounds
    return elements


def wait_for(text: str, timeout: float = 20.0) -> dict[str, str]:
    deadline = time.monotonic() + timeout
    seen: dict[str, str] = {}
    while time.monotonic() < deadline:
        seen = read_screen() or seen
        if text in seen:
            return seen
        time.sleep(1)
    raise RuntimeError(f"{text!r} not found. Last texts: {list(seen)!a}")


def center(bounds: str) -> tuple[int, int]:
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", bounds))
    return (x1 + x2) // 2, (y1 + y2) // 2


def main() -> int:
    tap = "--no-tap" not in sys.argv
    try:
        adb("shell", "am", "force-stop", "com.android.settings")
        adb("shell", "am", "start", "-W", "-a", "android.settings.SETTINGS")
        before = wait_for(TARGET)
        if EXPECTED in before:
            raise RuntimeError(f"{EXPECTED!r} is visible before the tap")
        x, y = center(before[TARGET])
        if tap:
            adb("shell", "input", "tap", str(x), str(y))
        wait_for(EXPECTED)
    except RuntimeError as error:
        print(f"FAIL: {error}")
        return 1
    print(f"PASS: tapped ({x}, {y}) and {EXPECTED!r} appeared")
    return 0


if __name__ == "__main__":
    sys.exit(main())