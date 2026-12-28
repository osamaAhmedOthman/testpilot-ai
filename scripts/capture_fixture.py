"""Save the current emulator screen's UI XML as a test fixture.

Usage: uv run python scripts/capture_fixture.py <name>
Only fixed adb commands are run; <name> is used only for the local file name.
"""

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
DEVICE_FILE = "/sdcard/testpilot_dump.xml"


def adb(serial: str, *args: str) -> str:
    result = subprocess.run(
        ["adb", "-s", serial, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    output = result.stdout + result.stderr
    if result.returncode != 0:
        sys.exit(f"adb {' '.join(args)} failed:\n{output}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name", help="lowercase letters, digits, underscore")
    parser.add_argument("--serial", default="emulator-5554")
    args = parser.parse_args()

    if not re.fullmatch(r"[a-z0-9_]+", args.name):
        sys.exit("name must use only a-z, 0-9 and _")

    target = FIXTURES / f"{args.name}.xml"
    if target.exists():
        sys.exit(f"{target} already exists. Pick another name.")

    # Remove the old dump first, so a failed dump can't hand us a stale screen.
    adb(args.serial, "shell", "rm", "-f", DEVICE_FILE)

    # uiautomator can print an error and still exit with code 0.
    output = adb(args.serial, "shell", "uiautomator", "dump", DEVICE_FILE)
    if "dumped to" not in output:
        sys.exit(f"UI dump failed:\n{output}")

    # pull copies the bytes as they are. PowerShell 5.1 '>' would re-encode them.
    FIXTURES.mkdir(parents=True, exist_ok=True)
    adb(args.serial, "pull", DEVICE_FILE, str(target))

    nodes = list(ET.parse(target).getroot().iter("node"))
    no_text = sum(1 for n in nodes if not n.get("text"))
    edit_texts = sum(1 for n in nodes if n.get("class") == "android.widget.EditText")
    texts = [n.get("text") for n in nodes if n.get("text")]

    print(f"saved: {target}")
    print(f"size: {target.stat().st_size} bytes")
    print(f"nodes: {len(nodes)}")
    print(f"nodes without text: {no_text}")
    print(f"EditText nodes: {edit_texts}")
    print(f"texts: {texts}")


if __name__ == "__main__":
    main()
