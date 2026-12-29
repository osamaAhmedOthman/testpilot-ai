"""Live check of install, reset, launch and crash detection with a real APK.

Usage: uv run python -m testpilot_ai.apk_check <apk path> <package>
This deletes the app's data. Use it only on the test emulator.
"""

import argparse
import time
from pathlib import Path

from testpilot_ai.android.controller import AndroidController, run_adb


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("apk", type=Path)
    parser.add_argument("package")
    args = parser.parse_args()
    device = AndroidController()

    device.install(args.apk)
    print("PASS install")

    device.reset(args.package)
    print("PASS reset (pm reported success)")

    device.clear_crashes()
    device.launch(args.package)
    device.wait_for(package=args.package, timeout=20)
    print("PASS launch")

    if device.crashed(args.package):
        raise SystemExit("FAIL: the app crashed on launch")
    print("PASS no crash after launch")

    # Force a crash to prove detection works. This is a test-only command,
    # so it is deliberately not one of the controller's actions.
    run_adb(["-s", device.serial, "shell", "am", "crash", args.package])
    for _ in range(10):
        if device.crashed(args.package):
            break
        time.sleep(0.5)
    else:
        raise SystemExit("FAIL: the forced crash was not detected")
    print("PASS crash detected")
    device.stop(args.package)


if __name__ == "__main__":
    main()
