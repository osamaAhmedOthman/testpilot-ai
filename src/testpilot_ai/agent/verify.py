"""Decide PASS or FAIL from the device, never from the model."""

from typing import Literal

from testpilot_ai.android.controller import AndroidController

Verdict = Literal["PASS", "FAIL", "INCONCLUSIVE"]


def check_note_saved(
    device: AndroidController, package: str, title: str
) -> tuple[Verdict, str]:
    """Restart the app and look for the title, which proves the note was saved."""
    if device.crashed(package):
        return "FAIL", "the app crashed"
    device.stop(package)
    device.launch(package)
    screen = device.wait_for(package=package, timeout=20)
    if device.crashed(package):
        return "FAIL", "the app crashed on restart"
    app = [e for e in screen if e.package == package]
    if any(e.class_name.endswith("EditText") for e in app):
        return "INCONCLUSIVE", "restart did not open the notes list"
    matches = sum(e.text == title for e in app)
    if matches != 1:
        return "FAIL", f"title found {matches} times after restart, expected 1"
    return "PASS", "title found once after restart"
